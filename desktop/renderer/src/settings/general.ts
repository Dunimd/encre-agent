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

// @ts-nocheck
import { getState, setSettings, setCustomCommands, setTheme, setThemePreference, setThemeSkin, setPermissionPolicies, subscribe, showToast, isEnabled } from "../core/state.js";
import { send } from "../core/ws.js";
import { waitForModelValidation, onWechatScanResult, refreshAllData } from "../core/stream.js";
import { setModelConfigs, setMcpServers, setSkillsList, setSubAgents } from "../core/state.js";
import type { ModelConfigMeta, MCPServerConfig, SkillInfo, ModelCatalog, McpCatalog, McpProviderEntry, ProviderEntry, ProfileData, CustomCommand, UsageStatsSessionEntry } from "../core/types.js";
import { defaultSearchFilter } from "../core/types.js";
import { Dialog } from "../ui/dialog.js";
import {
  bindTargetModelSelection,
  parseTargetModelSelection,
  readTargetModelSelection,
  renderTargetModelSelection,
  serializeTargetModelSelection,
} from "./model-selection.js";
import { t, initLocale, setLocale, getLocale, getIntlLocale, clearLocaleCache, onLocaleChange, LOCALES, type Locale } from "../features/i18n.js";
import { generalSectionsHtml, bindGeneralSections } from "../features/plugin_contributions.js";
import { settingsCard, lucideIcon, settingsItemDivider, settingsItemInfo, settingsItemRow, settingsItemControl, modelFormRow, modelFormLabel, modelFormHelpButton, spinnerHtml } from "../ui/primitives.js";
import { normalizeToolTimelineMode } from "../chat/timeline.js";
import { platformIconHtml, searchEngineIconSrc } from "../ui/icons.js";
import { formatShortcut } from "../ui/shortcut-display.js";
// Chart.js is lazy-loaded on first render of the usage panel (see
// _renderUsageSection), which keeps it out of startup parsing.
import { showTooltipAt, hideTooltip } from "../ui/tooltip.js";
import { SEARCH_ENGINES, getDefaultSearchEngine } from "../features/browser.js";
import { searchSettingsNavItems, SEARCH_FILTER_META, SETTINGS_NAV_ITEMS } from "../features/search.js";
import { setSearchFilter } from "../core/state.js";
import { isDemoMode } from "../features/demo_mode.js";
import type { DropdownOption } from "../ui/dropdown.js";
import { iconButton } from "../ui/icon-button.js";
import { runListReorder } from "../ui/drag.js";
import { getAvailableTimezones, getTimeDisplaySettings, getLocaleTimeDefaults, formatConfiguredTime } from "../core/format.js";

export function modeHintImpl(this: any, modeKey: string): string {
  return `<span class="mode-hint-icon" data-tooltip="${this.esc(t(modeKey))}">
    ${lucideIcon("circle-alert")}
  </span>`;
}

const DEVICE_PERMISSION_CATEGORIES = [
  "system",
  "hardware",
  "gpu",
  "display",
  "network",
  "location",
  "sensors",
  "battery",
  "input",
] as const;

function readDevicePermissions(settings: Record<string, any>): Record<string, boolean> {
  let raw: any = settings.device_permissions;
  if (typeof raw === "string") {
    try {
      raw = JSON.parse(raw);
    } catch {
      raw = {};
    }
  }
  const out: Record<string, boolean> = {};
  for (const cat of DEVICE_PERMISSION_CATEGORIES) {
    const v = raw && typeof raw === "object" ? raw[cat] : undefined;
    out[cat] = v === undefined ? true : typeof v === "string" ? isEnabled(v) : Boolean(v);
  }
  return out;
}

export function renderGeneralImpl(this: any): void {
  // The network-proxy sub-page (and any other inline editor on this panel)
  // owns the surface while open — re-rendering underneath would destroy the
  // mounted editor's bindings. Mirrors the guard the model/assist panels use.
  if (this._panelEditorActive("general")) return;
  const st = getState();
  const s = st.settings;

  const currentLang = getLocale();
  this.updateSidebarNav();
  const currentLinkBehavior = s.default_link_behavior === "in_app" ? "in_app" : "system";
  const currentSendMode = (s.shortcut_send_mode as string) || "enter";
  const currentStartupMode = (s.startup_session_mode as string) || "normal";
  const currentStartupBehavior = (s.startup_session_behavior as string) || "new";
  const currentTimePrefs = getTimeDisplaySettings();

  const langOptions: DropdownOption[] = LOCALES.map((c) => ({ id: c, label: t(`language.${c}`) }));
  // Demo mode pins the UI to English; keep the language control visibly locked.
  const demoOn = isDemoMode();

  // Disable a rendered dropdown: dim the wrapper and mark the trigger disabled
  // so it is skipped by keyboard focus and assistive tech, not only visually.
  const lockDropdown = (html: string, locked: boolean): string =>
    locked
      ? html
          .replace('class="settings-dropdown-wrap"', 'class="settings-dropdown-wrap is-disabled"')
          .replace(
            'class="settings-dropdown-trigger"',
            'class="settings-dropdown-trigger" disabled aria-disabled="true"',
          )
      : html;

  const behaviorOptions: DropdownOption[] = [
    { id: "system", label: t("settings.systemBrowser") },
    { id: "in_app", label: t("settings.inApp") },
  ];

  const sendModes: DropdownOption[] = [
    { id: "enter", label: t("settings.enterSend") },
    { id: "ctrl_enter", label: t("settings.ctrlEnterSend") },
  ];

  const startupModes: DropdownOption[] = [
    { id: "normal", label: t("settings.normalMode") },
    { id: "workspace", label: t("settings.workspaceMode") },
    { id: "automation", label: t("settings.automationMode") },
  ];

  const startupBehaviors: DropdownOption[] = [
    { id: "new", label: t("settings.startupNew") },
    { id: "last", label: t("settings.startupLast") },
  ];

  const timezoneOptions: DropdownOption[] = getAvailableTimezones().map((zone) => ({
    id: zone,
    label: zone === "system" ? t("settings.timezoneSystem") : zone,
  }));
  const dateFormatOptions: DropdownOption[] = [
    { id: "YYYY-MM-DD", label: t("settings.dateFormatYmd") },
    { id: "MM/DD/YYYY", label: t("settings.dateFormatMdy") },
    { id: "DD/MM/YYYY", label: t("settings.dateFormatDmy") },
    { id: "YYYY/MM/DD", label: t("settings.dateFormatYmdSlash") },
    { id: "DD.MM.YYYY", label: t("settings.dateFormatDmyDot") },
  ];
  const timeFormatOptionsFor = (ms: number, timezone: string): DropdownOption[] => [
    { id: "24h", label: `${t("settings.timeFormat24h")} (${formatConfiguredTime(ms, { timeFormat: "24h", timezone })})` },
    { id: "12h", label: `${t("settings.timeFormat12h")} (${formatConfiguredTime(ms, { timeFormat: "12h", timezone })})` },
  ];
  const timeFormatOptions: DropdownOption[] = timeFormatOptionsFor(Date.now(), currentTimePrefs.timezone);

  this.panels.general.innerHTML = `
    <div class="settings-section-title">${lucideIcon("settings", "lucide section-title-icon")} ${t("settings.basicSettings")}</div>
    ${settingsCard()}
      ${settingsItemRow(settingsItemInfo(t("settings.language"), t("settings.languageDesc")), `${settingsItemControl()}
          ${lockDropdown(this.renderDropdown("dd-lang", langOptions, currentLang, (v) => { if (isDemoMode()) return; this.saveSetting("language", v); this.renderGeneral(); }), demoOn)}
        </div>`)}
    </div>

    <div class="settings-section-title">${lucideIcon("pencil", "lucide section-title-icon")} ${t("settings.preferences")}</div>
    ${settingsCard()}
      ${settingsItemRow(settingsItemInfo(t("settings.shortcutSendMode"), t("settings.shortcutSendModeDesc")), `${settingsItemControl()}
          ${this.renderDropdown("dd-send", sendModes, currentSendMode, (v) => { this.saveSetting("shortcut_send_mode", v); this.renderGeneral(); })}
        </div>`)}
      ${settingsItemDivider()}
      ${settingsItemRow(settingsItemInfo(t("settings.startupSessionMode"), t("settings.startupSessionModeDesc")), `${settingsItemControl()}
          ${this.renderDropdown("dd-startup", startupModes, currentStartupMode, (v) => { this.saveSetting("startup_session_mode", v); this.renderGeneral(); })}
        </div>`)}
      ${settingsItemDivider()}
      ${settingsItemRow(settingsItemInfo(t("settings.startupSessionBehavior"), t("settings.startupSessionBehaviorDesc")), `${settingsItemControl()}
          ${lockDropdown(
            this.renderDropdown("dd-startup-behavior", startupBehaviors, currentStartupBehavior, (v) => { this.saveSetting("startup_session_behavior", v); this.renderGeneral(); }),
            currentStartupMode === "automation",
          )}
        </div>`)}
      ${settingsItemDivider()}
      ${settingsItemRow(settingsItemInfo(t("settings.localLinkBehavior"), t("settings.localLinkBehaviorDesc")), `${settingsItemControl()}
          ${this.renderDropdown("dd-link", behaviorOptions, currentLinkBehavior, (v) => { this.saveSetting("default_link_behavior", v); this.renderGeneral(); })}
        </div>`)}
      ${settingsItemDivider()}
      ${settingsItemRow(settingsItemInfo(t("settings.subAgentAutoOpenTitle"), t("settings.subAgentAutoOpenDesc")), `${settingsItemControl()}
          <label class="toggle-switch">
            <input type="checkbox" id="sub-agent-auto-open-toggle" ${s.sub_agent_auto_open_view === undefined || isEnabled(s.sub_agent_auto_open_view) ? "checked" : ""} />
            <span class="toggle-slider"></span>
          </label>
        </div>`)}
      ${settingsItemDivider()}
      ${settingsItemRow(settingsItemInfo(t("settings.automationAutoOpenTitle"), t("settings.automationAutoOpenDesc")), `${settingsItemControl()}
          <label class="toggle-switch">
            <input type="checkbox" id="automation-auto-open-toggle" ${isEnabled(s.automation_auto_open_view) ? "checked" : ""} />
            <span class="toggle-slider"></span>
          </label>
        </div>`)}
      ${settingsItemDivider()}
      ${settingsItemRow(settingsItemInfo(t("settings.esdSidebarLauncherTitle"), t("settings.esdSidebarLauncherDesc")), `${settingsItemControl()}
          <label class="toggle-switch">
            <input type="checkbox" id="esd-sidebar-launcher-toggle" ${(s.esd_sidebar_launcher === undefined || s.esd_sidebar_launcher === null || s.esd_sidebar_launcher === "" || isEnabled(s.esd_sidebar_launcher)) ? "checked" : ""} />
            <span class="toggle-slider"></span>
          </label>
        </div>`)}
    </div>

    <div class="settings-section-title">${lucideIcon("clock", "lucide section-title-icon")} ${t("settings.timeDisplay")}</div>
    ${settingsCard()}
      ${settingsItemRow(settingsItemInfo(t("settings.timezone"), t("settings.timezoneDesc")), `${settingsItemControl()}
          ${this.renderDropdown("dd-timezone", timezoneOptions, currentTimePrefs.timezone, (v) => { this.saveSetting("timezone", v); this.renderGeneral(); })}
        </div>`)}
      ${settingsItemDivider()}
      ${settingsItemRow(settingsItemInfo(t("settings.dateFormat"), t("settings.dateFormatDesc")), `${settingsItemControl()}
          ${this.renderDropdown("dd-date-format", dateFormatOptions, currentTimePrefs.dateFormat, (v) => { this.saveSetting("date_format", v); this.renderGeneral(); })}
        </div>`)}
      ${settingsItemDivider()}
      ${settingsItemRow(settingsItemInfo(t("settings.timeFormat"), t("settings.timeFormatDesc")), `${settingsItemControl()}
          ${this.renderDropdown("dd-time-format", timeFormatOptions, currentTimePrefs.timeFormat, (v) => { this.saveSetting("time_format", v); this.renderGeneral(); })}
        </div>`)}
    </div>

    <!-- Service section -->
    <div class="settings-section-title">${lucideIcon("server", "lucide section-title-icon")} ${t("settings.service")}</div>
    ${settingsCard(' id="service-settings-card"')}
      ${settingsItemRow(settingsItemInfo(t("settings.autoStart"), t("settings.autoStartDesc")), `${settingsItemControl()}
          <label class="toggle-switch">
            <input type="checkbox" id="auto-start-checkbox" />
            <span class="toggle-slider"></span>
          </label>
        </div>`)}
      ${settingsItemDivider()}
      ${settingsItemRow(settingsItemInfo(t("settings.preventSleepTitle"), t("settings.preventSleepDesc")), `${settingsItemControl()}
          <label class="toggle-switch">
            <input type="checkbox" id="prevent-sleep-toggle" ${isEnabled(s.prevent_sleep) ? "checked" : ""} />
            <span class="toggle-slider"></span>
          </label>
        </div>`)}
    </div>

    <!-- Device permissions: app-wide authority, edited in the same
         inline sub-page pattern as the network proxy.  The sub-page
         holds the master switch and every category toggle. -->
    <div class="settings-section-title">${lucideIcon("shield-half", "lucide section-title-icon")} ${t("settings.devicePermissions")}</div>
    ${settingsCard()}
      ${settingsItemRow(settingsItemInfo(t("settings.deviceContextEnabled"), t("settings.deviceContextEnabledDesc")), `${settingsItemControl()}
          <button class="btn-icon" id="open-device-permissions" data-tooltip="${t("settings.configure")}">
            ${lucideIcon("arrow-up-right")}
          </button>
        </div>`)}
    </div>

    <!-- Agent safety: domain fetch policy.  Enforcement lives in the
         harness permission layer (EncreSafetyEngine), not here; this panel
         only edits the persisted config value.  Low-risk auto-approval is
         NOT configured here -- it is built into permission mode "auto"
         (check_yolo_permission + EncreAutoSafetyClassifier).  The rules
         are edited in the same inline sub-page pattern as the network
         proxy and device permissions. -->
    <div class="settings-section-title">${lucideIcon("shield-check", "lucide section-title-icon")} ${t("settings.fetchDomainPolicy")}</div>
    ${settingsCard()}
      ${settingsItemRow(settingsItemInfo(t("settings.fetchDomainPolicy"), t("settings.fetchDomainPolicyDesc")), `${settingsItemControl()}
          <button class="btn-icon" id="open-fetch-domain-policy" data-tooltip="${t("settings.configure")}">
            ${lucideIcon("arrow-up-right")}
          </button>
        </div>`)}
    </div>

    <!-- Network section: proxy mode for every outbound backend request -->
    <div class="settings-section-title">${lucideIcon("globe", "lucide section-title-icon")} ${t("settings.networkSection")}</div>
    ${settingsCard()}
      ${settingsItemRow(settingsItemInfo(t("settings.networkProxy"), t("settings.networkProxyDesc")), `${settingsItemControl()}
          <button class="btn-icon" id="open-network-proxy" data-tooltip="${t("settings.configure")}">
            ${lucideIcon("arrow-up-right")}
          </button>
        </div>`)}
    </div>

    ${generalSectionsHtml(this)}`;

  // Bind dropdowns
  this.bindDropdown("dd-lang", (v) => { if (isDemoMode()) return; this.saveSetting("language", v); this.renderGeneral(); });
  this.bindDropdown("dd-send", (v) => { this.saveSetting("shortcut_send_mode", v); this.renderGeneral(); });
  this.bindDropdown("dd-startup", (v) => { this.saveSetting("startup_session_mode", v); this.renderGeneral(); });
  this.bindDropdown("dd-startup-behavior", (v) => { this.saveSetting("startup_session_behavior", v); this.renderGeneral(); });
  this.bindDropdown("dd-link", (v) => { this.saveSetting("default_link_behavior", v); this.renderGeneral(); });
  this.bindDropdown("dd-timezone", (v) => { this.saveSetting("timezone", v); this.renderGeneral(); });
  this.bindDropdown("dd-date-format", (v) => { this.saveSetting("date_format", v); this.renderGeneral(); });
  this.bindDropdown("dd-time-format", (v) => { this.saveSetting("time_format", v); this.renderGeneral(); });

  // Keep the 24h / 12h examples in sync with the actual clock while the
  // General panel is open, using the configured timezone.
  if (this._timePreviewTimer) {
    clearInterval(this._timePreviewTimer);
    this._timePreviewTimer = null;
  }
  const refreshTimeFormatPreviews = () => {
    const wrap = document.getElementById("dd-time-format-wrap");
    const settingsOpen = document.getElementById("app")?.classList.contains("settings-mode");
    if (!wrap || !settingsOpen || this.currentPanel !== "general") {
      if (this._timePreviewTimer) {
        clearInterval(this._timePreviewTimer);
        this._timePreviewTimer = null;
      }
      return;
    }
    const prefs = getTimeDisplaySettings();
    const options = timeFormatOptionsFor(Date.now(), prefs.timezone);
    for (const opt of options) {
      const item = wrap.querySelector<HTMLElement>(`.settings-dropdown-item[data-value="${opt.id}"]`);
      if (!item) continue;
      item.setAttribute("data-label", opt.label);
      const label = item.querySelector<HTMLElement>(".settings-dropdown-item-label");
      if (label) label.textContent = opt.label;
    }
    const current = options.find((o) => o.id === prefs.timeFormat) || options[0];
    const triggerLabel = wrap.querySelector<HTMLElement>("#dd-time-format-trigger .settings-dropdown-item-label");
    if (triggerLabel && current) triggerLabel.textContent = current.label;
  };
  this._timePreviewTimer = setInterval(refreshTimeFormatPreviews, 1000);

  // Network proxy sub-page (inline panel editor, same as the assist cards).
  this.panels.general.querySelector("#open-network-proxy")?.addEventListener("click", () => this._openNetworkProxyEditor());
  // Device permissions sub-page (same inline panel editor pattern).
  this.panels.general.querySelector("#open-device-permissions")?.addEventListener("click", () => this._openDevicePermissionsEditor());
  // Domain fetch policy sub-page (same inline panel editor pattern).
  this.panels.general.querySelector("#open-fetch-domain-policy")?.addEventListener("click", () => this._openFetchDomainPolicyEditor());

  // Plugin-contributed rows inside the General page (toggle/select/text).
  bindGeneralSections(this.panels.general, this);

  // Sub-agent auto-open toggle (default ON)
  document.getElementById("sub-agent-auto-open-toggle")?.addEventListener("change", (e) => {
    const checked = (e.target as HTMLInputElement).checked;
    this.saveSetting("sub_agent_auto_open_view", checked ? "true" : "false");
  });

  // Demo mode toggle lives in the Developer panel (renderDeveloper); the
  // app-level subscription applies (or releases) the forced English + light
  // theme environment when the flag changes.

  // Automation auto-open toggle (default OFF)
  document.getElementById("automation-auto-open-toggle")?.addEventListener("change", (e) => {
    const checked = (e.target as HTMLInputElement).checked;
    this.saveSetting("automation_auto_open_view", checked ? "true" : "false");
  });

  // ESD sidebar launcher toggle (default OFF). When ON, a quick "ESD" button
  // appears in the main window's sidebar between the plugin market and All
  // tasks (see app.ts syncEsdLauncher); when OFF it is removed entirely.
  document.getElementById("esd-sidebar-launcher-toggle")?.addEventListener("change", (e) => {
    const checked = (e.target as HTMLInputElement).checked;
    this.saveSetting("esd_sidebar_launcher", checked ? "true" : "false");
  });

  // Auto-start toggle
  const electronAPI = window.electronAPI;
  if (electronAPI) {
    (async () => {
      try {
        const autoStart = await electronAPI.getAutoStart();
        const checkbox = document.getElementById("auto-start-checkbox") as HTMLInputElement;
        if (checkbox) {
          checkbox.checked = autoStart;
          checkbox.addEventListener("change", async () => {
            const enabled = checkbox.checked;
            const result = await window.electronAPI!.setAutoStart(enabled);
            if (!result.success) {
              if (typeof showToast === "function") {
                showToast("Error", result.error || "", "error", "Settings");
              }
              checkbox.checked = !enabled;
            }
          });
        }
      } catch (err) {
        console.error("Failed to get auto-start setting:", err);
      }
    })();
  }

  // Prevent-computer-sleep toggle (lives in the Service section, under
  // auto-start).  Persisting via saveSetting also drives the app-level settings
  // subscription, which forwards the value to the main process
  // (powerSaveBlocker) — so the OS wake lock follows this switch and is
  // restored on cold start from the same config.
  document.getElementById("prevent-sleep-toggle")?.addEventListener("change", (e) => {
    const checked = (e.target as HTMLInputElement).checked;
    this.saveSetting("prevent_sleep", checked ? "true" : "false");
  });

  if (typeof (window as any).lucide !== "undefined") {
    (window as any).lucide.createIcons({ root: this.panels.general });
  }
}

/**
 * Reply-flow panel: the reply-related presentation preferences, plus the
 * fixed per-mode turn budgets. Drives are not user-selectable: goal is a
 * one-sentence auto drive, spec is a file drive. The mode rows reuse the
 * same target icon set as the Goal/Spec entries in the "+" menu, and the
 * budgets are preset dropdowns (unlimited / capped / never).
 */
export function renderFlowImpl(this: any): void {
  if (this._panelEditorActive("flow")) return;
  const st = getState();
  const s = st.settings;
  const currentLangPref = (s.language_preference as string) || "auto";
  const currentSubLangPref = (s.sub_agent_language_preference as string) || "auto";

  // Every bundled UI locale is offered for the reply language, so the picker
  // and the backend ``prompts/language/*.prompt`` files cover the same set.
  // Locales are listed alphabetically by code (A→Z), matching the app-language
  // switcher's LOCALES order; only the native display labels differ.
  const LANG_ORDER: readonly string[] = ["ar", "de", "en", "es", "he", "ja", "ko", "pt", "tr", "zh", "zh-Hant"];
  const langPrefOptions: DropdownOption[] = [
    { id: "auto", label: t("language.autoFollow") },
    ...LANG_ORDER.map((code) => ({ id: code, label: t(`language.${code}`) })),
  ];
  // Sub-agent reply language: "auto" follows the main agent's resolved reply
  // language (default).  Same language list -- no duplicated English entry.
  const subLangPrefOptions: DropdownOption[] = [
    { id: "auto", label: t("language.autoFollowMain") },
    ...LANG_ORDER.map((code) => ({ id: code, label: t(`language.${code}`) })),
  ];

  // Preset turn budgets for the goal/spec state machine: -1 = unlimited,
  // 0 = never auto-push, a positive preset = that many pushes at most.
  // Anything unset falls back to the unlimited entry.
  const turnOptions: DropdownOption[] = [
    { id: "-1", label: t("flow.turnsUnlimited") },
    { id: "50", label: `50 ${t("flow.turnsUnit")}` },
    { id: "25", label: `25 ${t("flow.turnsUnit")}` },
    { id: "10", label: `10 ${t("flow.turnsUnit")}` },
    { id: "5", label: `5 ${t("flow.turnsUnit")}` },
    { id: "0", label: t("flow.turnsNever") },
  ];
  const turnIds = new Set(turnOptions.map((o) => o.id));
  const normTurns = (raw: unknown): string => {
    const v = String(raw ?? "").trim();
    return turnIds.has(v) ? v : "-1";
  };
  // Assistant execution run: two real states only. `folded` collects the run
  // into one collapsible segment, `full` leaves every card open in place.
  const timelineOptions: DropdownOption[] = [
    { id: "folded", label: t("flow.timelineConcise") },
    { id: "full", label: t("flow.timelineFull") },
  ];
  const timelineMode = normalizeToolTimelineMode(s.tool_timeline_mode);

  this.panels.flow.innerHTML = `
    <div class="settings-section-title">${lucideIcon("message-circle", "lucide section-title-icon")} ${t("flow.replySection")}</div>
    ${settingsCard()}
      ${settingsItemRow(settingsItemInfo(t("settings.languagePreference"), t("settings.languagePreferenceDesc")), `${settingsItemControl()}
          ${this.renderDropdown("dd-lang-pref", langPrefOptions, currentLangPref, () => {})}
        </div>`)}
      ${settingsItemDivider()}
      ${settingsItemRow(settingsItemInfo(t("settings.subAgentLanguagePreference"), t("settings.subAgentLanguagePreferenceDesc")), `${settingsItemControl()}
          ${this.renderDropdown("dd-sub-lang-pref", subLangPrefOptions, currentSubLangPref, () => {})}
        </div>`)}
      ${settingsItemDivider()}
      ${settingsItemRow(settingsItemInfo(t("settings.autoExpandTitle"), t("settings.autoExpandDesc")), `${settingsItemControl()}
          <label class="toggle-switch">
            <input type="checkbox" id="auto-expand-toggle" ${isEnabled(s.auto_expand) ? "checked" : ""} />
            <span class="toggle-slider"></span>
          </label>
        </div>`)}
      ${settingsItemDivider()}
      ${settingsItemRow(settingsItemInfo(t("flow.timelineDensity"), t("flow.timelineDensityDesc")), `${settingsItemControl()}
          ${this.renderDropdown("dd-timeline-mode", timelineOptions, timelineMode, () => {})}
        </div>`)}
    </div>

    <div class="settings-section-title">${lucideIcon("bell", "lucide section-title-icon")} ${t("flow.notifySection")}</div>
    ${settingsCard()}
      ${settingsItemRow(settingsItemInfo(t("flow.notifyTitle"), t("flow.notifyDesc")), `${settingsItemControl()}
          <label class="toggle-switch">
            <input type="checkbox" id="task-complete-notify-toggle" ${(s.task_complete_notify === undefined || isEnabled(s.task_complete_notify)) ? "checked" : ""} />
            <span class="toggle-slider"></span>
          </label>
        </div>`)}
    </div>

    <div class="settings-section-title">${lucideIcon("target", "lucide section-title-icon")} ${t("flow.modeSection")}</div>
    ${settingsCard()}
      ${settingsItemRow(settingsItemInfo(t("flow.goalMaxTurns"), t("flow.goalMaxTurnsDesc")), `${settingsItemControl()}
          ${this.renderDropdown("dd-goal-turns", turnOptions, normTurns(s.goal_mode_max_turns), () => {})}
        </div>`)}
      ${settingsItemDivider()}
      ${settingsItemRow(settingsItemInfo(t("flow.specMaxTurns"), t("flow.specMaxTurnsDesc")), `${settingsItemControl()}
          ${this.renderDropdown("dd-spec-turns", turnOptions, normTurns(s.spec_mode_max_turns), () => {})}
        </div>`)}
    </div>`;

  this.bindDropdown("dd-lang-pref", (v) => { this.saveSetting("language_preference", v); this.renderFlow(); });
  this.bindDropdown("dd-sub-lang-pref", (v) => { this.saveSetting("sub_agent_language_preference", v); this.renderFlow(); });
  this.bindDropdown("dd-timeline-mode", (v) => { this.saveSetting("tool_timeline_mode", v); this.renderFlow(); });

  // Turn budgets: -1 unlimited, 0 never push, a positive preset caps the
  // pushes.  The dropdown switches in place, so only the store write is
  // needed here.
  this.bindDropdown("dd-goal-turns", (v) => this.saveSetting("goal_mode_max_turns", v));
  this.bindDropdown("dd-spec-turns", (v) => this.saveSetting("spec_mode_max_turns", v));

  // Auto-expand toggle
  this.panels.flow.querySelector("#auto-expand-toggle")?.addEventListener("change", (e) => {
    const checked = (e.target as HTMLInputElement).checked;
    this.saveSetting("auto_expand", checked ? "true" : "false");
  });

  // Task-completion notification toggle
  this.panels.flow.querySelector("#task-complete-notify-toggle")?.addEventListener("change", (e) => {
    const checked = (e.target as HTMLInputElement).checked;
    this.saveSetting("task_complete_notify", checked ? "true" : "false");
  });

  if (typeof (window as any).lucide !== "undefined") {
    (window as any).lucide.createIcons({ root: this.panels.flow });
  }
}

/** Keybind rows shared by the shortcuts panel view and the inline editor card. */
export function shortcutsRowsHtmlImpl(this: any): string {
  const keybindsCfg = (getState().settings.keybinds as any);
  const binds: any[] = keybindsCfg?.keybinds || [];

  const categories = new Map<string, Array<{ id: string; keys: string[]; desc: string }>>();
  for (const b of binds) {
    const cat = b.category || "general";
    if (!categories.has(cat)) categories.set(cat, []);
    categories.get(cat)!.push({ id: b.id, keys: b.keys, desc: b.description || b.id });
  }

  const CAT_LABELS: Record<string, string> = {
    application: t("settings.shortcutCategoryApplication"),
    session: t("settings.shortcutCategorySession"),
    messages: t("settings.shortcutCategoryMessages"),
    input: t("settings.shortcutCategoryInput"),
    modes: t("settings.shortcutCategoryModes"),
    navigation: t("settings.shortcutCategoryNavigation"),
    search: t("settings.shortcutCategorySearch"),
    settings: t("settings.shortcutCategorySettings"),
    panels: t("settings.shortcutCategoryPanels"),
    automation: t("settings.shortcutCategoryAutomation"),
    workspace: t("settings.shortcutCategoryWorkspace"),
    notifications: t("settings.shortcutCategoryNotifications"),
    appearance: t("settings.shortcutCategoryAppearance"),
    general: t("settings.shortcutCategoryGeneral"),
    browser: t("settings.shortcutCategoryBrowser"),
  };

  // The browser/ESD section always renders as its own bottom section, below
  // Workspace / Notifications, rather than being folded into whichever
  // position the persisted keybind array happens to have.
  const order: string[] = [];
  for (const cat of categories.keys()) if (cat !== "browser") order.push(cat);
  if (categories.has("browser")) order.push("browser");

  let rowsHtml = "";
  for (const cat of order) {
    const items = categories.get(cat)!;
    rowsHtml += `<div class="shortcut-category-label">${this.esc(CAT_LABELS[cat] || cat)}</div>`;
    for (const item of items) {
      const displayKeys = item.keys && item.keys.length > 0 ? formatShortcut(item.keys[0]) : "—";
      const desc = t("shortcuts." + item.id) || item.desc;
      const isRecording = this._recordingShortcutId === item.id;
      // Live countdown label — survives panel re-renders mid-recording by
      // recomputing from the shared deadline instead of a captured value.
      const recRemain = this._recordingDeadline
        ? Math.max(1, Math.ceil((this._recordingDeadline - Date.now()) / 1000))
        : 20;
      const recUrgent = recRemain <= 5 ? " urgent" : "";
      rowsHtml += `
      <div class="settings-item-row shortcut-row" data-id="${item.id}">
        <div class="settings-item-info">
          <div class="settings-item-title">${this.esc(desc)}</div>
        </div>
        ${settingsItemControl()}
          <button class="shortcut-key-btn${isRecording ? " recording" + recUrgent : ""}" data-id="${item.id}">${isRecording ? `${spinnerHtml()}${recRemain}` : this.esc(displayKeys)}</button>
        </div>
      </div>`;
    }
  }

  return rowsHtml;
}

/** The Memory panel's Shortcuts row opens this card — the same sub-page
 * shape as the Assist panel's rows, so keybinds are configured inside a
 * card rather than stacked inline in the panel. */
export function openShortcutsEditorImpl(this: any): void {
  const bodyHtml = `
      <div class="settings-item-desc" style="margin: 0 0 16px; padding: 0 2px;">${t("settings.shortcutsDisabledDesc")}</div>
      ${settingsCard(' id="shortcuts-editor-card"')}${this.shortcutsRowsHtml()}</div>`;
  // Real-time card: `footer: "none"` drops the save/cancel row and the
  // unified arrow contract keeps the top-bar arrow up as the only exit —
  // no per-open style flips needed.
  const { overlay } = this._showFormDialog(t("settings.keyboardShortcuts"), bodyHtml, true, { footer: "none" });
  this._keepPanelEditorClean(overlay);

  if (typeof (window as any).lucide !== "undefined") {
    (window as any).lucide.createIcons({ root: overlay });
  }

  const card = overlay.querySelector<HTMLElement>("#shortcuts-editor-card");
  if (!card) return;
  this._shortcutsEditorCard = card;
  this.bindShortcutsCard(card);
}

/** Repaint an open shortcuts card in place so its recording labels stay live. */
export function refreshOpenShortcutsEditorImpl(this: any): void {
  const card = this._shortcutsEditorCard as HTMLElement | null | undefined;
  if (!card) return;
  if (!card.isConnected) {
    this._shortcutsEditorCard = null;
    return;
  }
  card.innerHTML = this.shortcutsRowsHtml();
  this.bindShortcutsCard(card);
}

export function renderShortcutsImpl(this: any): void {
  this.panels.shortcuts.innerHTML = `
    <div class="settings-section-title">${lucideIcon("keyboard", "lucide section-title-icon")} ${t("settings.keyboardShortcuts")}</div>
    <div class="settings-item-desc" style="margin: -8px 0 16px; padding: 0 2px;">${t("settings.shortcutsDisabledDesc")}</div>
    ${settingsCard(' id="shortcuts-card"')}${this.shortcutsRowsHtml()}</div>`;

  if (typeof (window as any).lucide !== "undefined") {
    (window as any).lucide.createIcons({ root: this.panels.shortcuts });
  }

  const card = this.panels.shortcuts.querySelector<HTMLElement>("#shortcuts-card");
  if (card) this.bindShortcutsCard(card);

  // An open shortcuts card repaints in place so its countdown stays live.
  this.refreshOpenShortcutsEditor();
}

/** Wire every key button in `card` to the recorder. */
export function bindShortcutsCardImpl(this: any, card: HTMLElement): void {
  card.querySelectorAll<HTMLButtonElement>(".shortcut-key-btn").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      const id = btn.getAttribute("data-id");
      if (!id) return;

      // Fully tear down a recording already in progress — whether the user
      // clicks the same button (cancel) or a different one (switch target).
      // The recording button's label must be restored here: the countdown
      // left it showing a frozen number, which read as two buttons
      // "recording" at once.
      const wasRecording = this._recordingShortcutId;
      if (wasRecording) {
        document.removeEventListener("keydown", this._captureHandler as any, true);
        this._captureHandler = null;
        this._stopShortcutCountdown();
        this._recordingShortcutId = null;
        delete document.documentElement.dataset.shortcutRecording;
        (window as any).electronAPI?.setWinKeyCapture?.(false);
        const prevBtn = card.querySelector<HTMLButtonElement>(`.shortcut-key-btn[data-id="${wasRecording}"]`);
        if (prevBtn) {
          const prev = ((getState().settings.keybinds as any)?.keybinds || []).find((b: any) => b.id === wasRecording);
          prevBtn.textContent = prev?.keys && prev.keys.length ? formatShortcut(prev.keys[0]) : "—";
          prevBtn.classList.remove("recording", "urgent");
        }
      }

      // Clicking the already-recording button just cancels.
      if (wasRecording === id) {
        this.renderShortcuts();
        return;
      }

      this._recordingShortcutId = id;
      document.documentElement.dataset.shortcutRecording = "true";
      // Let the Win / Cmd key reach the recorder as a modifier instead of
      // being swallowed by the OS (Start menu on Windows).
      (window as any).electronAPI?.setWinKeyCapture?.(true);
      const allBtns = card.querySelectorAll<HTMLButtonElement>(".shortcut-key-btn");
      allBtns.forEach((b) => b.classList.remove("recording", "urgent"));
      btn.classList.add("recording");

      const stopRecording = () => {
        this._recordingShortcutId = null;
        this._stopShortcutCountdown();
        delete document.documentElement.dataset.shortcutRecording;
        (window as any).electronAPI?.setWinKeyCapture?.(false);
      };

      // 20-second recording window. The button ticks down the remaining
      // seconds; hitting zero cancels the recording whatever the user is
      // doing — no modifier held, no key pressed, doesn't matter.
      const deadline = Date.now() + 20_000;
      const tick = () => {
        const remain = Math.max(0, Math.ceil((deadline - Date.now()) / 1000));
        if (remain <= 0) {
          stopRecording();
          document.removeEventListener("keydown", this._captureHandler as any, true);
          this._captureHandler = null;
          this.renderShortcuts();
          return;
        }
        btn.textContent = String(remain);
        // Last 5s: flip to the danger tint (styles.css .recording.urgent).
        btn.classList.toggle("urgent", remain <= 5);
      };
      this._recordingDeadline = deadline;
      btn.textContent = "20";
      this._recordingTimer = setInterval(tick, 250);

      this._captureHandler = async (ev: KeyboardEvent) => {
        ev.preventDefault();
        ev.stopPropagation();

        if (ev.repeat) return;

        // Escape cancels recording — it must not be captured as a shortcut,
        // and it must not be eaten by the global keydown dispatcher either.
        if (ev.key === "Escape") {
          stopRecording();
          this.renderShortcuts();
          document.removeEventListener("keydown", this._captureHandler!, true);
          return;
        }

        // Ignore modifier-only key presses
        if (ev.key === "Control" || ev.key === "Meta" || ev.key === "Alt" || ev.key === "Shift") {
          return;
        }

        const parts: string[] = [];
        if (ev.ctrlKey || ev.metaKey) parts.push("ctrlcmd");
        if (ev.altKey) parts.push("alt");
        if (ev.shiftKey) parts.push("shift");

        const key = ev.key;
        const mappedKey = key === "Escape" ? "escape"
          : key === " " ? "space"
          : key === "," ? ","
          : key === "." ? "."
          : key === "`" ? "`"
          : key === "=" ? "="
          : key === "-" ? "-"
          : key === "[" ? "["
          : key === "]" ? "]"
          : key === ";" ? ";"
          : key === "'" ? "'"
          : key === "\\" ? "\\"
          : key === "/" ? "/"
          : key.toLowerCase();
        parts.push(mappedKey);
        const pattern = parts.join("+");

        stopRecording();

        const cfg = (getState().settings.keybinds as any);
        const allBinds: any[] = cfg?.keybinds ? [...cfg.keybinds] : [];
        const target = allBinds.find((b: any) => b.id === id);

        // Conflict detection — check if another shortcut already uses this key combo
        if (target) {
          const conflict = allBinds.find((b: any) => b.id !== id && b.keys && b.keys.includes(pattern));
          if (conflict) {
            const conflictName = t(`shortcuts.${conflict.id}` as any) || conflict.description || conflict.id;
            const msg = t("settings.shortcutConflict").replace("{0}", conflictName);
            const ok = await Dialog.confirm(t("settings.shortcutConflictTitle"), msg, { scope: "panel" });
            if (!ok) {
              this.renderShortcuts();
              document.removeEventListener("keydown", this._captureHandler!, true);
              return;
            }
            // Remove the conflicting key from the other shortcut
            conflict.keys = conflict.keys.filter((k: string) => k !== pattern);
          }

          const existingIdx = target.keys.indexOf(pattern);
          if (existingIdx >= 0) target.keys.splice(existingIdx, 1);
          if (target.keys.length === 0) target.keys = [pattern];
          else target.keys[0] = pattern;
        }

        const updated = { ...cfg, keybinds: allBinds };
        setSettings({ ...getState().settings, keybinds: updated });
        send({ type: "configure", config: { keybinds: updated } });
        // localStorage fallback — survive backend crypto failure across restarts
        try { localStorage.setItem("encre_keybinds", JSON.stringify(updated)); } catch { /* ignore */ }
        this.renderShortcuts();

        document.removeEventListener("keydown", this._captureHandler!, true);
      };

      document.addEventListener("keydown", this._captureHandler, true);
    });
  });
}

export function saveSettingImpl(this: any, key: string, value: string): void {
  const patch: Record<string, string> = { [key]: value };
  if (key === "language") {
    const locale = value as Locale;
    if ((LOCALES as readonly string[]).includes(locale)) {
      // A language switch also adopts that language's best-fit date format,
      // clock format and timezone so the whole time UI stays consistent.
      const defaults = getLocaleTimeDefaults(locale);
      patch.timezone = defaults.timezone;
      patch.date_format = defaults.dateFormat;
      patch.time_format = defaults.timeFormat;
      setLocale(locale);
      this.updateSidebarNav();
    }
  }
  setSettings({ ...getState().settings, ...patch });
  send({ type: "configure", config: patch });
}

export function saveThemeImpl(this: any, value: string): void {
  const current = { ...getState().settings, theme: value };
  setSettings(current);
  setThemePreference(value as "system" | "dark" | "light");
  // "system" resolves light: the main process pins nativeTheme.themeSource
  // to light, so the OS is never actually dark while this pref is active.
  setTheme(value === "dark" ? "dark" : "light");
  localStorage.setItem("encre-theme", value);
  send({ type: "configure", config: { theme: value } });
  this.renderPersonalization();
}

/**
 * Persists and applies the colour skin.  The palette swap is a pure CSS
 * variable change ([data-skin] selects themes/<skin>.css); it applies
 * synchronously so the settings row and the palette can never disagree.
 */
export function saveSkinImpl(this: any, value: string): void {
  setThemeSkin(value);
  const current = { ...getState().settings, theme_skin: value };
  setSettings(current);
  localStorage.setItem("encre-theme-skin", value);
  send({ type: "configure", config: { theme_skin: value } });
  // Mirror the skin onto the tray popup (main process caches it for cold
  // starts; the popup repaints via the tray-data push).
  try {
    window.electronAPI?.traySkinUpdate?.(value);
  } catch {
    // Tray bridge unavailable (e.g. non-Electron host): tray keeps last skin.
  }
  this.renderPersonalization();
}

/**
 * Device-permissions sub-page — the app-wide master switch plus one switch
 * per device category, opened from General like the network-proxy editor.
 *
 * Every change applies immediately (there is no draft): the backend enforces
 * the values in provider collection, the plugin resource API, the `device` /
 * `computer` tools and the safety engine, and the desktop browser mirrors the
 * location / display / input / system categories through browser-options.
 * The master switch only gates the categories; their values are preserved so
 * turning it back on restores the previous selection.
 */
export function openDevicePermissionsEditorImpl(this: any): void {
  const s = getState().settings;
  const masterEnabled = s.device_context_enabled === undefined || isEnabled(s.device_context_enabled);
  const perms = readDevicePermissions(s);

  const bodyHtml = `
    ${settingsCard()}
      ${settingsItemRow(settingsItemInfo(t("settings.deviceContextEnabled"), t("settings.deviceContextEnabledDesc")), `${settingsItemControl()}
          <label class="toggle-switch">
            <input type="checkbox" id="device-context-enabled" ${masterEnabled ? "checked" : ""} />
            <span class="toggle-slider"></span>
          </label>
        </div>`)}
      ${DEVICE_PERMISSION_CATEGORIES.map((cat) => `${settingsItemDivider()}
      ${settingsItemRow(settingsItemInfo(t(`settings.deviceCategory_${cat}`), t(`settings.deviceCategoryDesc_${cat}`)), `${settingsItemControl()}
          <label class="toggle-switch">
            <input type="checkbox" class="device-permission-toggle" data-category="${cat}" ${masterEnabled && perms[cat] ? "checked" : ""} ${masterEnabled ? "" : "disabled"} />
            <span class="toggle-slider"></span>
          </label>
        </div>`)}`).join("")}
    </div>`;

  // No footer: every switch is real-time, exactly like the non-manual proxy
  // modes.  The back arrow is the single exit and never asks to discard.
  const { overlay } = this._showFormDialog(t("settings.devicePermissions"), bodyHtml, true, {
    back: true,
    footer: "none",
  });
  const masterInput = overlay.querySelector<HTMLInputElement>("#device-context-enabled");
  const categoryInputs = Array.from(overlay.querySelectorAll<HTMLInputElement>(".device-permission-toggle"));

  const syncCategoryAvailability = (): void => {
    const enabled = !!masterInput?.checked;
    for (const input of categoryInputs) input.disabled = !enabled;
  };

  masterInput?.addEventListener("change", () => {
    const enabled = masterInput.checked;
    const nextPerms = readDevicePermissions(getState().settings);
    const config = {
      device_context_enabled: enabled ? "true" : "false",
      device_permissions: nextPerms,
    };
    setSettings({ ...getState().settings, ...config });
    send({ type: "configure", config });
    syncCategoryAvailability();
  });

  for (const input of categoryInputs) {
    input.addEventListener("change", () => {
      const category = input.dataset.category || "";
      if (!category) return;
      const nextPerms = readDevicePermissions(getState().settings);
      nextPerms[category] = input.checked;
      setSettings({ ...getState().settings, device_permissions: nextPerms });
      send({ type: "configure", config: { device_permissions: nextPerms } });
    });
  }

  syncCategoryAvailability();
}

/** System network-proxy sub-page — an inline panel card (inline-editor host,
 * general is in INLINE_EDITOR_PANELS) that behaves like the model provider
 * form.
 *
 * The footer (Cancel / Save) only exists for the custom-proxy draft: picking
 * "manual" turns the card into a draft that Save persists in one `configure`
 * and Cancel (or the shell's discard prompt when leaving settings) throws
 * away.  The other two modes have nothing to type, so each selection applies
 * at once (apply-at-once) and the footer stays hidden.
 *
 * Modes:
 *   system — inherit whatever the OS / launcher environment exposes (the
 *            backend snapshots env at boot and probes getproxies());
 *   manual — the fields below build the tunnel URL; host and port are required
 *            because a manual proxy without them cannot be dialled;
 *   direct — every managed proxy env var is cleared.
 */
export function openNetworkProxyEditorImpl(this: any): void {
  const s = getState().settings;
  const str = (key: string, fallback: string): string => {
    const v = s[key];
    return typeof v === "string" ? v : fallback;
  };
  const mode = str("network_proxy_mode", "system");
  const scheme = str("network_proxy_scheme", "http");
  const host = str("network_proxy_host", "");
  const username = str("network_proxy_username", "");
  const password = str("network_proxy_password", "");
  const bypass = str("network_proxy_bypass", "");
  let port = Number(s.network_proxy_port ?? 0);
  if (!Number.isFinite(port) || port < 0) port = 0;

  const modeOptions: DropdownOption[] = [
    { id: "system", label: t("settings.proxyModeSystem") },
    { id: "manual", label: t("settings.proxyModeManual") },
    { id: "direct", label: t("settings.proxyModeDirect") },
  ];
  const schemeOptions: DropdownOption[] = [
    { id: "http", label: "HTTP" },
    { id: "https", label: "HTTPS" },
    { id: "socks5", label: "SOCKS5" },
  ];

  const manualHidden = mode !== "manual" ? "display:none" : "";
  // Same field idiom as the model provider form: one `.model-form-row` per
  // field, label on top (`.model-form-label`), control filling the row, and
  // the hint for a non-obvious field parked behind a `?` (`model-form-help-btn`,
  // built by ui/primitives' modelFormHelpButton) instead of a second line of
  // body text under the label.
  const help = (hintKey: string): string => modelFormHelpButton(this.esc(t(hintKey)));
  const row = (
    forId: string,
    labelKey: string,
    controlHtml: string,
    opts: { hintKey?: string; required?: boolean } = {},
  ): string =>
    modelFormRow(`${modelFormLabel(forId, "", opts.hintKey ? " model-form-label--inline" : "")}${opts.required ? '<span class="model-form-required">*</span>' : ""}${t(labelKey)}${opts.hintKey ? help(opts.hintKey) : ""}</label>${controlHtml}`);
  const dropdownRow = (id: string, labelKey: string, options: DropdownOption[], current: string): string =>
    row(id, labelKey, `<div class="model-form-dropdown-row">${this.renderDropdown(id, options, current, () => {})}</div>`);

  const bodyHtml = `
    ${dropdownRow("dd-network-proxy-mode", "settings.proxyMode", modeOptions, mode)}
    <div id="network-manual-fields" style="${manualHidden}">
      ${dropdownRow("dd-network-proxy-scheme", "settings.proxyScheme", schemeOptions, scheme)}
      ${row(
        "network-proxy-host",
        "settings.proxyHost",
        `<input type="text" id="network-proxy-host" class="model-form-input" placeholder="127.0.0.1" value="${this.esc(host)}" autocomplete="off" spellcheck="false" />`,
        { required: true },
      )}
      ${row(
        "network-proxy-port",
        "settings.proxyPort",
        `<input type="number" id="network-proxy-port" class="model-form-input" value="${port || 7890}" min="1" max="65535" step="1" />`,
        { required: true },
      )}
      ${row(
        "network-proxy-username",
        "settings.proxyUsername",
        `<input type="text" id="network-proxy-username" class="model-form-input" placeholder="user" value="${this.esc(username)}" autocomplete="off" spellcheck="false" />`,
        { hintKey: "settings.proxyUsernameDesc" },
      )}
      ${row(
        "network-proxy-password",
        "settings.proxyPassword",
        `<div class="model-form-input-wrap">
          <input type="password" id="network-proxy-password" class="model-form-input model-form-input--reveal" placeholder="password" value="${this.esc(password)}" autocomplete="off" spellcheck="false" />
          <button class="model-form-eye-btn" type="button" data-eye-target="network-proxy-password" title="${t("settings.revealSecret")}"><i data-lucide="eye"></i></button>
        </div>`,
      )}
      ${row(
        "network-proxy-bypass",
        "settings.proxyBypass",
        `<input type="text" id="network-proxy-bypass" class="model-form-input" placeholder="localhost,127.0.0.1" value="${this.esc(bypass)}" autocomplete="off" spellcheck="false" />`,
        { hintKey: "settings.proxyBypassDesc" },
      )}
    </div>`;

  // The back arrow is always visible on this editor: the mode picker changes
  // the footer (manual shows Save/Cancel, system/direct are real-time), and
  // flipping the arrow alongside it made the chrome look inconsistent. The
  // arrow is the single exit — in manual mode it behaves like Cancel (asks
  // about unsaved changes), in system/direct it closes silently.
  const { overlay, close, rebaseline } = this._showFormDialog(t("settings.networkProxyTitle"), bodyHtml, true, { back: true });
  const okBtn = overlay.querySelector<HTMLButtonElement>("#dialog-form-ok");
  const footer = overlay.querySelector<HTMLElement>(".dialog-footer");
  if (okBtn) okBtn.textContent = t("common.save");
  this._bindEyeToggles(overlay);

  let draftMode = mode;
  let draftScheme = scheme;
  const readText = (id: string): string =>
    (overlay.querySelector<HTMLInputElement>(`#${id}`)?.value ?? "").trim();

  // Shared persist routine: validates the manual fields, then writes the whole
  // card in one `configure` (the backend rebuilds the managed proxy env from
  // the complete key set), mirrored into local state as usual.  Returns false
  // when the manual draft is incomplete so the caller can keep it open.
  const persist = (): boolean => {
    const host = readText("network-proxy-host");
    const port = Number(readText("network-proxy-port") || 0);
    // A manual proxy cannot be dialled without an address, and a port outside
    // 1-65535 is not a port: both are required, so refuse to save until they
    // are there (system/direct ignore them).
    if (draftMode === "manual" && (!host || !(port >= 1 && port <= 65535))) {
      showToast(t("common.pleaseFillRequired"), "", "error", "Settings");
      return false;
    }
    const config = {
      network_proxy_mode: draftMode,
      network_proxy_scheme: draftScheme,
      network_proxy_host: host,
      network_proxy_port: String(port || 0),
      network_proxy_username: readText("network-proxy-username"),
      network_proxy_password: overlay.querySelector<HTMLInputElement>("#network-proxy-password")?.value ?? "",
      network_proxy_bypass: readText("network-proxy-bypass"),
    };
    setSettings({ ...getState().settings, ...config });
    send({ type: "configure", config });
    return true;
  };

  // Cancel / Save are only meaningful for the custom-proxy draft.  System and
  // direct have nothing to type: hide the footer and let every selection
  // apply at once. The back arrow stays visible in all modes (it is the one
  // consistent exit), so only the footer row is toggled here.
  const syncFooter = (): void => {
    const manual = draftMode === "manual";
    if (footer) footer.style.display = manual ? "" : "none";
  };
  syncFooter();

  // The mode picker reveals/hides the manual card; manual keeps the draft
  // flow, the other two modes persist immediately.
  this.bindDropdown("dd-network-proxy-mode", (v: string) => {
    draftMode = v;
    const manual = overlay.querySelector("#network-manual-fields") as HTMLElement | null;
    if (manual) manual.style.display = v === "manual" ? "" : "none";
    syncFooter();
    if (v !== "manual") {
      // System/direct are real-time: the moment the mode changes the whole
      // card is saved.  Re-snapshot the dirty baseline so closing via the
      // now-visible back arrow never asks "discard changes" for values that
      // were already persisted.
      if (persist()) rebaseline();
    }
  });
  this.bindDropdown("dd-network-proxy-scheme", (v: string) => { draftScheme = v; });
  // Port: clamp in place on commit (blur/steppers) so the field never shows a
  // value the save would reject.  No backend call — this is a draft.
  overlay.querySelector<HTMLInputElement>("#network-proxy-port")?.addEventListener("change", (e) => {
    const input = e.target as HTMLInputElement;
    const n = Math.max(0, Math.min(65535, Math.floor(Number(input.value) || 0)));
    input.value = String(n);
  });

  // Nothing is written while the manual draft is open: Save persists the whole
  // card in one go and Cancel (or the shell's discard prompt when leaving
  // settings) throws the draft away.
  okBtn?.addEventListener("click", () => {
    if (!persist()) return;
    close();
  });
}

/**
 * Domain-fetch-policy sub-page — the allow/deny table enforced by the
 * permission layer (EncreSafetyEngine) and the policy proxy, opened from
 * General like the network-proxy editor.
 *
 * Rules are edited as rows in the model-provider row idiom: drag grip,
 * full-width pattern input, per-row verdict dropdown, remove button and an
 * enable/disable toggle (`.prov-model-row` / `.prov-model-main`).  There is
 * no global default verdict: every host is governed by its own enabled
 * rules, and Save persists `fetch_domain_policy` as
 * ``{pattern: {verdict, enabled}}`` in one `configure` patch.  Cancel (or
 * the back arrow / shell discard prompt) throws the draft away.
 */
export function openFetchDomainPolicyEditorImpl(this: any): void {
  const s = getState().settings;
  const verdictOptions: DropdownOption[] = [
    { id: "allow", label: t("permissions.allow") },
    { id: "deny", label: t("permissions.deny") },
  ];
  // The backend stores the policy as a pattern -> rule object (legacy bare
  // verdict strings are still accepted); tolerate a legacy JSON string so an
  // old overlay value still opens as rows.
  const readRules = (): Array<{ pattern: string; verdict: string; enabled: boolean }> => {
    let raw: any = s.fetch_domain_policy;
    if (typeof raw === "string") {
      try {
        raw = JSON.parse(raw);
      } catch {
        raw = {};
      }
    }
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) return [];
    return Object.entries(raw).map(([pattern, rule]) => {
      const obj = rule && typeof rule === "object" && !Array.isArray(rule) ? (rule as any) : null;
      const verdict = obj ? String(obj.verdict || "") : String(rule || "");
      return {
        pattern: String(pattern),
        verdict: verdict === "deny" ? "deny" : "allow",
        enabled: obj ? obj.enabled !== false : true,
      };
    });
  };
  let rowSeq = 0;

  const makeRuleRow = (pattern = "", verdict = "allow", enabled = true): string => {
    const id = `dd-domain-verdict-${++rowSeq}`;
    const safeVerdict = verdict === "deny" ? "deny" : "allow";
    return `
      <div class="prov-model-row domain-rule-row" data-verdict="${safeVerdict}" data-dropdown-id="${id}">
        <div class="prov-model-main domain-rule-main">
          <span class="prov-model-drag" draggable="true" data-tooltip="${t("settings.modelDragHint")}">${lucideIcon("grip-vertical")}</span>
          <input type="text" class="model-form-input domain-rule-pattern" placeholder="*.example.com" value="${this.esc(pattern)}" autocomplete="off" spellcheck="false" />
          <div class="model-form-dropdown-row domain-rule-verdict">
            ${this.renderDropdown(id, verdictOptions, safeVerdict, () => {})}
          </div>
          ${iconButton({ extraClass: "mcp-env-remove", tooltip: t("settings.remove") })}
          <label class="prov-model-enable" data-tooltip="${t("settings.enabled")}">
            <span class="toggle-switch toggle-sm">
              <input type="checkbox" class="domain-rule-enabled" ${enabled ? "checked" : ""} />
              <span class="toggle-slider"></span>
            </span>
          </label>
        </div>
      </div>`;
  };

  const initialRows = readRules()
    .map((rule) => makeRuleRow(rule.pattern, rule.verdict, rule.enabled))
    .join("");
  const bodyHtml = `
    <div class="model-form-row" style="flex-direction:column;align-items:stretch">
      <div class="prov-sec-row">
        <span class="prov-sec-label">${t("settings.rules")}</span>
        <div class="prov-sec-actions">
          <button type="button" class="btn-icon" id="domain-add-rule" data-tooltip="${this.esc(t("settings.fetchDomainAddRule"))}">
            ${lucideIcon("plus")}
          </button>
        </div>
      </div>
      <div id="domain-rule-list">${initialRows}</div>
    </div>`;

  // Footer carries Save/Cancel, so the top-bar back arrow is suppressed
  // (same rule as every other form dialog with a footer).
  const { overlay, close } = this._showFormDialog(t("settings.fetchDomainPolicy"), bodyHtml, true);
  const okBtn = overlay.querySelector<HTMLButtonElement>("#dialog-form-ok");
  if (okBtn) okBtn.textContent = t("common.save");
  const list = overlay.querySelector<HTMLElement>("#domain-rule-list");

  const bindRuleRow = (row: HTMLElement): void => {
    const id = row.dataset.dropdownId || "";
    if (!id) return;
    this.bindDropdown(
      id,
      (val: string) => {
        row.dataset.verdict = val === "deny" ? "deny" : "allow";
      },
      row,
    );
  };
  overlay.querySelectorAll<HTMLElement>(".domain-rule-row").forEach(bindRuleRow);

  overlay.querySelector("#domain-add-rule")?.addEventListener("click", () => {
    if (!list) return;
    const tmp = document.createElement("div");
    tmp.innerHTML = makeRuleRow();
    const row = tmp.firstElementChild as HTMLElement | null;
    if (!row) return;
    list.appendChild(row);
    bindRuleRow(row);
    row.querySelector<HTMLInputElement>(".domain-rule-pattern")?.focus();
    // Newly inserted nodes need their lucide icons created, otherwise the
    // remove button renders as an empty shell.
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: row });
    }
  });

  list?.addEventListener("click", (e) => {
    const btn = (e.target as HTMLElement).closest(".mcp-env-remove");
    if (btn) (btn.closest(".domain-rule-row") as HTMLElement | null)?.remove();
  });

  // Drag-to-reorder the rule rows — the same shared sortable-list binding
  // the provider model rows use; DOM order is read back at save time.
  if (list) {
    runListReorder(list, {
      itemSelector: ".domain-rule-row",
      handleSelector: ".prov-model-drag",
      dragKind: "row",
      mode: "dom",
    });
  }

  const persist = (): boolean => {
    const rules: Record<string, { verdict: string; enabled: boolean }> = {};
    let invalid = "";
    overlay.querySelectorAll<HTMLElement>(".domain-rule-row").forEach((row) => {
      const pattern = (row.querySelector<HTMLInputElement>(".domain-rule-pattern")?.value || "")
        .trim()
        .toLowerCase();
      if (!pattern) return;
      // Same grammar the SSRF guard matches: `*`, `*.example.com` or an
      // exact host; anything with a scheme, path or whitespace is refused.
      if (!/^(\*|(\*\.)?[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*)$/.test(pattern)) {
        invalid = pattern;
        return;
      }
      rules[pattern] = {
        verdict: row.dataset.verdict === "deny" ? "deny" : "allow",
        enabled: Boolean(row.querySelector<HTMLInputElement>(".domain-rule-enabled")?.checked),
      };
    });
    if (invalid) {
      showToast(t("common.invalidHost"), invalid, "error", "Settings");
      return false;
    }
    const config = { fetch_domain_policy: rules };
    setSettings({ ...getState().settings, ...config });
    send({ type: "configure", config });
    return true;
  };

  okBtn?.addEventListener("click", () => {
    if (!persist()) return;
    close();
  });
}

export function escImpl(s: string): string {
  return String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

export function _maxTokensDefaultImpl(_backendType: string, context?: number): number {
  // No per-provider default output budget: the provider catalog ships no such
  // table.  An explicit context window caps the value; 0 means "unset".
  if (context && context > 0) {
    return context;
  }
  return 0;
}
