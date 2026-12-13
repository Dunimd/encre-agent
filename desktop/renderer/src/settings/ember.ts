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
 * Ember panel: the unified home of the Ember governor card, self-evolution
 * settings (growth, autonomy, designated-model, dream, directives),
 * environment awareness toggles and the two graph editors (evolution and
 * memory).  Every control merge-writes through the backend's admin endpoint
 * (`/evolution/config`); the evolution-graph editor is a timeline SVG of the
 * memory corpus's supersede lineages fed from `/evolution/tree`, while the
 * memory graph editor opens the unchanged relationship-graph control.
 *
 * Every exported function receives the settings panel instance as `this`
 * and reads its evolution state (`_evolutionConfig`) and shared helpers
 * (dropdown rendering, escaping) from it.
 */
import { t } from "../features/i18n.js";
import { isDemoMode, demoModelName, demoItemName } from "../features/demo_mode.js";
import { loadEmberStatus } from "../features/ember/ember.js";
import { subscribe, getState } from "../core/state.js";
import { modelProviderDisplayNameImpl } from "../app-model-selector.js";
import type { DropdownOption } from "../ui/dropdown.js";
import type { EmberStatusEvent } from "../core/types.js";
import { lucideIcon, settingsCard, settingsItemDivider, settingsItemInfo, settingsItemRow, settingsItemControl } from "../ui/primitives.js";

/** One day bucket of the backend `belief_flow` projection. */
interface BeliefDay {
  date: string;
  strengthened: number;
  weakened: number;
  recalled: number;
}

const _BELIEF_CHART_W = 600;

/** Diverging bars: belief strengthened (up) versus corrected (down), per day. */
function _beliefBars(days: BeliefDay[]): string {
  const height = 78;
  const mid = height / 2;
  const span = mid - 8;
  const peak = Math.max(1, ...days.map((day) => Math.max(day.strengthened, day.weakened)));
  const step = _BELIEF_CHART_W / Math.max(1, days.length);
  const width = Math.min(9, step * 0.34);
  const bars = days
    .map((day, index) => {
      const center = step * (index + 0.5);
      const up = (day.strengthened / peak) * span;
      const down = (day.weakened / peak) * span;
      const upBar = up > 0
        ? `<rect class="ember-growth-positive" x="${(center - width - 1).toFixed(1)}" y="${(mid - up).toFixed(1)}" width="${width.toFixed(1)}" height="${up.toFixed(1)}" rx="2"/>`
        : "";
      const downBar = down > 0
        ? `<rect class="ember-growth-negative" x="${(center + 1).toFixed(1)}" y="${mid.toFixed(1)}" width="${width.toFixed(1)}" height="${down.toFixed(1)}" rx="2"/>`
        : "";
      return upBar + downBar;
    })
    .join("");
  return `<svg class="ember-growth-svg" viewBox="0 0 ${_BELIEF_CHART_W} ${height}" preserveAspectRatio="none" aria-hidden="true">
    <line class="ember-growth-axis-line" x1="0" y1="${mid}" x2="${_BELIEF_CHART_W}" y2="${mid}"/>
    ${bars}
  </svg>`;
}

/** Recall line: how often the corpus was retrieved, per day. */
function _beliefRecall(days: BeliefDay[]): string {
  const height = 44;
  const top = 6;
  const bottom = height - 6;
  const peak = Math.max(1, ...days.map((day) => day.recalled));
  const step = _BELIEF_CHART_W / Math.max(1, days.length);
  const points = days.map((day, index) => {
    const x = step * (index + 0.5);
    const y = bottom - (day.recalled / peak) * (bottom - top);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  });
  const line = points.length > 0 ? `M ${points.join(" L ")}` : "";
  const area = points.length > 1
    ? `${line} L ${(step * (days.length - 0.5)).toFixed(1)},${bottom} L ${(step * 0.5).toFixed(1)},${bottom} Z`
    : "";
  const last = points.length > 0 ? points[points.length - 1].split(",") : ["0", "0"];
  return `<svg class="ember-growth-svg" viewBox="0 0 ${_BELIEF_CHART_W} ${height}" preserveAspectRatio="none" aria-hidden="true">
    ${area ? `<path class="ember-growth-recall-area" d="${area}"/>` : ""}
    ${line ? `<path class="ember-growth-recall-line" d="${line}"/>` : ""}
    <circle class="ember-growth-recall-dot" cx="${last[0]}" cy="${last[1]}" r="2.2"/>
  </svg>`;
}

/**
 * Draw the growth card from the backend `belief_flow` projection.
 *
 * Two real series, nothing synthetic: the confidence-history deltas (beliefs
 * confirmed versus corrected) and the recall stamps.  Styling lives in
 * `270-ember.css` so the card inherits the theme instead of hard-coding one.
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
    return `<div class="ember-growth-empty">${t("settings.evolutionGrowthEmpty")}</div>`;
  }
  const outcomes = strengthened + weakened;
  const rate = outcomes > 0 ? `${Math.round((strengthened / outcomes) * 100)}%` : "—";
  const metric = (label: string, value: string, tone?: string): string =>
    `<div class="ember-growth-metric"><span>${label}</span><b${tone ? ` class="${tone}"` : ""}>${value}</b></div>`;
  return `<div class="ember-growth-metrics">
    ${metric(t("settings.evolutionEvidenceConfirmed"), String(strengthened), "is-up")}
    ${metric(t("settings.evolutionEvidenceContradicted"), String(weakened), weakened > 0 ? "is-down" : undefined)}
    ${metric(t("settings.evolutionEvidenceRetrieved"), String(recalled))}
    ${metric(t("settings.evolutionEvidenceRate"), rate)}
  </div>
  <div class="ember-growth-panel">
    <div class="ember-growth-panel-head"><span>${t("settings.evolutionEvidence")}</span><small>${t("settings.evolutionEvidenceDesc")}</small></div>
    ${_beliefBars(days)}
  </div>
  <div class="ember-growth-panel">
    <div class="ember-growth-panel-head"><span>${t("settings.evolutionEvidenceRetrieved")}</span><small>${t("settings.evolutionGrowthRecallNote")}</small></div>
    ${_beliefRecall(days)}
  </div>
  <div class="ember-growth-range"><span>${days[0].date.slice(5)}</span><span>${days[days.length - 1].date.slice(5)}</span></div>`;
}

type EmberConfigValue = string | number | boolean;

interface EmberField {
  key: string;
  titleKey: string;
  descKey: string;
  kind: "bool" | "select";
  options: DropdownOption[];
  /** Optional second key rendered beside the primary select (quiet hours). */
  pairKey?: string;
}

const EMBER_CONFIG_DEFAULTS: Record<string, EmberConfigValue> = {
  dream_enabled: true,
  dream_hour: 0,
  env_app_scan: false,
  env_file_scan: false,
  autonomy_enabled: true,
  autonomy_daily_budget: 6,
  autonomy_quiet_start: 0,
  autonomy_quiet_end: 7,
  autonomy_idle_after: 1800,
  autonomy_max_turns: 8,
  autonomy_tick: 600,
  evolution_model: "",
  evolution_longhaul_model: "",
  idle_consolidation: true,
  dream_min_interval_hours: 6,
  dream_tools_enabled: false,
  dream_tool_write: false,
  dream_tool_budget: 12,
  deep_exploration: false,
  deep_tool_budget: 60,
  proactive_report_enabled: true,
  proactive_report_quiet_start: 22,
  proactive_report_quiet_end: 8,
  proactive_report_daily_budget: 12,
  proactive_report_min_gap_seconds: 900,
};

const emberDropdownId = (key: string): string => `evo-cfg-${key.replace(/_/g, "-")}`;
const emberDropdownOptions = new Map<string, DropdownOption[]>();
const emberDropdownKeys = new Map<string, string>();

function withCurrentOption(options: DropdownOption[], value: string): DropdownOption[] {
  if (!value || options.some((option) => option.id === value)) return options;
  return [...options, { id: value, label: value }];
}

function updateEmberStatusLight(panel: HTMLElement, status: EmberStatusEvent["status"]): void {
  const light = panel.querySelector<HTMLElement>("#ember-status-light");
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
    ? inFlight ? t("settings.emberLightRunning") : t("settings.emberLightOnline")
    : state === "waiting"
      ? t("settings.emberLightWaiting")
      : t("settings.emberLightPaused");
  light.title = state === "online"
    ? label
    : state === "waiting"
      ? t("settings.emberLightWaitingDesc")
      : t("settings.emberLightPausedDesc");
  light.setAttribute("aria-label", label);
}

function updateEmberAutonomySummary(panel: HTMLElement, cfg: Record<string, any>): void {
  const budget = panel.querySelector("#ember-stat-autonomy");
  if (budget) {
    const spent = Number((budget as HTMLElement).dataset.spent || 0);
    const cap = Number(cfg.autonomy_daily_budget ?? 6);
    budget.innerHTML = `${spent}<small> / ${cap}</small>`;
  }
}

export function renderEmberPanelImpl(this: any): void {
    const panel = this.panels.ember as HTMLElement;
    const cfg = { ...EMBER_CONFIG_DEFAULTS, ...this._evolutionConfig } as Record<string, any>;
    const hourOptions: DropdownOption[] = Array.from({ length: 24 }, (_, hour) => ({
      id: String(hour),
      label: `${String(hour).padStart(2, "0")}:00`,
    }));
    // Same contract as the automation "execution model" picker: every option
    // carries the provider as a hint, so two models with similar names are
    // distinguishable.  "Follow the session model" spells out which model
    // that actually resolves to right now.
    const models = getState().modelConfigs || [];
    const activeIndex = Number(getState().activeModelIndex ?? -1);
    const modelOption = (model: any, index: number): DropdownOption => ({
      id: String(model.model_id ?? model.name ?? ""),
      label: isDemoMode()
        ? demoModelName(model.model_id)
        : String(model.name || model.model_id || ""),
      hint: modelProviderDisplayNameImpl.call(null, index),
    });
    const activeModel = models[activeIndex];
    const followHint = activeModel
      ? [modelOption(activeModel, activeIndex).label, modelProviderDisplayNameImpl.call(null, activeIndex)]
        .filter(Boolean)
        .join(" · ")
      : "";
    const modelOptions: DropdownOption[] = [
      { id: "", label: t("settings.followSessionModel"), hint: followHint },
      ...models
        .map((model, index) => ({ model, index }))
        .filter(({ model }) => model.enabled !== false)
        .map(({ model, index }) => modelOption(model, index)),
    ];
    const unit = (key: string, value: number): string => t(key, { n: String(value) });
    const numbered = (values: number[], unitKey: string): DropdownOption[] =>
      values.map((value) => ({ id: String(value), label: unit(unitKey, value) }));
    const duration = (entries: Array<[number, string]>): DropdownOption[] =>
      entries.map(([value, label]) => ({ id: String(value), label }));

    const boolField = (key: string, titleKey: string, descKey: string): EmberField => ({
      key, titleKey, descKey, kind: "bool", options: [],
    });
    const selectField = (
      key: string, titleKey: string, descKey: string, options: DropdownOption[], pairKey?: string,
    ): EmberField => ({ key, titleKey, descKey, kind: "select", options, pairKey });

    const groups: Array<{ titleKey: string; fields: EmberField[] }> = [
      {
        titleKey: "settings.emberGroupAutonomy",
        fields: [
          boolField("autonomy_enabled", "settings.evolutionAutonomy", "settings.evolutionAutonomyDesc"),
          selectField("autonomy_daily_budget", "settings.evolutionAutonomyBudget", "settings.evolutionAutonomyBudgetDesc",
            numbered([0, 1, 3, 6, 10, 20, 48], "settings.emberUnitRuns")),
          selectField("autonomy_idle_after", "settings.emberIdleAfter", "settings.emberIdleAfterDesc",
            duration([
              [300, unit("settings.emberUnitMinutes", 5)],
              [900, unit("settings.emberUnitMinutes", 15)],
              [1800, unit("settings.emberUnitMinutes", 30)],
              [3600, unit("settings.emberUnitHours", 1)],
              [7200, unit("settings.emberUnitHours", 2)],
              [21600, unit("settings.emberUnitHours", 6)],
            ])),
          selectField("autonomy_quiet_start", "settings.evolutionAutonomyQuiet", "settings.evolutionAutonomyQuietDesc", hourOptions, "autonomy_quiet_end"),
          selectField("autonomy_max_turns", "settings.emberMaxTurns", "settings.emberMaxTurnsDesc",
            numbered([4, 8, 12, 20, 32], "settings.emberUnitTurns")),
          selectField("autonomy_tick", "settings.emberTick", "settings.emberTickDesc",
            duration([
              [30, unit("settings.emberUnitSeconds", 30)],
              [60, unit("settings.emberUnitMinutes", 1)],
              [300, unit("settings.emberUnitMinutes", 5)],
              [600, unit("settings.emberUnitMinutes", 10)],
              [1800, unit("settings.emberUnitMinutes", 30)],
              [3600, unit("settings.emberUnitHours", 1)],
            ])),
        ],
      },
      {
        titleKey: "settings.emberGroupConsolidation",
        fields: [
          boolField("dream_enabled", "settings.evolutionDream", "settings.evolutionDreamDesc"),
          selectField("dream_hour", "settings.evolutionDreamHour", "settings.evolutionDreamHourDesc", hourOptions),
          boolField("idle_consolidation", "settings.emberIdleConsolidation", "settings.emberIdleConsolidationDesc"),
          selectField("dream_min_interval_hours", "settings.emberDreamInterval", "settings.emberDreamIntervalDesc",
            numbered([0.5, 3, 6, 12, 24, 168], "settings.emberUnitHours")),
        ],
      },
      {
        titleKey: "settings.emberGroupTools",
        fields: [
          boolField("dream_tools_enabled", "settings.emberDreamTools", "settings.emberDreamToolsDesc"),
          boolField("dream_tool_write", "settings.emberDreamToolWrite", "settings.emberDreamToolWriteDesc"),
          selectField("dream_tool_budget", "settings.emberDreamToolBudget", "settings.emberDreamToolBudgetDesc",
            numbered([0, 6, 12, 24, 48, 100, 200], "settings.emberUnitCalls")),
          boolField("deep_exploration", "settings.emberDeepExploration", "settings.emberDeepExplorationDesc"),
          selectField("deep_tool_budget", "settings.emberDeepToolBudget", "settings.emberDeepToolBudgetDesc",
            numbered([0, 30, 60, 100, 160, 400], "settings.emberUnitCalls")),
        ],
      },
      {
        titleKey: "settings.emberGroupSenses",
        fields: [
          boolField("env_app_scan", "settings.evolutionEnvApp", "settings.evolutionEnvAppDesc"),
          boolField("env_file_scan", "settings.evolutionEnvFile", "settings.evolutionEnvFileDesc"),
        ],
      },
      {
        titleKey: "settings.emberGroupReports",
        fields: [
          boolField("proactive_report_enabled", "settings.emberReportEnabled", "settings.emberReportEnabledDesc"),
          selectField("proactive_report_quiet_start", "settings.emberReportQuietStart", "settings.emberReportQuietDesc", hourOptions, "proactive_report_quiet_end"),
          selectField("proactive_report_daily_budget", "settings.emberReportBudget", "settings.emberReportBudgetDesc",
            numbered([0, 6, 12, 24, 48, 100], "settings.emberUnitMessages")),
          selectField("proactive_report_min_gap_seconds", "settings.emberReportGap", "settings.emberReportGapDesc",
            duration([
              [0, t("settings.emberUnitNone")],
              [300, unit("settings.emberUnitMinutes", 5)],
              [900, unit("settings.emberUnitMinutes", 15)],
              [1800, unit("settings.emberUnitMinutes", 30)],
              [3600, unit("settings.emberUnitHours", 1)],
              [21600, unit("settings.emberUnitHours", 6)],
            ])),
        ],
      },
      {
        titleKey: "settings.emberGroupModels",
        fields: [
          selectField("evolution_model", "settings.evolutionModel", "settings.evolutionModelDesc", modelOptions),
          selectField("evolution_longhaul_model", "settings.evolutionLonghaulModel", "settings.evolutionLonghaulModelDesc", modelOptions),
        ],
      },
    ];

    const renderSelect = (key: string, options: DropdownOption[]): string => {
      const id = emberDropdownId(key);
      const value = String(cfg[key] ?? "");
      const current = withCurrentOption(options, value);
      emberDropdownOptions.set(id, current);
      emberDropdownKeys.set(id, key);
      return this.renderDropdown(id, current, value, () => {});
    };

    const renderField = (field: EmberField): string => {
      const info = settingsItemInfo(t(field.titleKey), t(field.descKey));
      if (field.kind === "bool") {
        const checked = cfg[field.key] !== false;
        return settingsItemRow(info, `${settingsItemControl()}
          <label class="toggle-switch">
            <input type="checkbox" data-ember-toggle="${field.key}" ${checked ? "checked" : ""} />
            <span class="toggle-slider"></span>
          </label>
        </div>`);
      }
      const pair = field.pairKey
        ? `<span class="ember-range-separator">–</span>${renderSelect(field.pairKey, field.options)}`
        : "";
      return settingsItemRow(info, `${settingsItemControl()}
        <div class="ember-time-range">${renderSelect(field.key, field.options)}${pair}</div>
      </div>`);
    };

    const managementRow = (id: string, titleKey: string, descKey: string): string =>
      settingsItemRow(
        settingsItemInfo(t(titleKey), t(descKey)),
        `${settingsItemControl()}<button type="button" class="btn-icon" id="${id}" data-tooltip="${t(titleKey)}">${lucideIcon("arrow-up-right")}</button></div>`,
      );

    const groupHtml = (titleKey: string, fields: EmberField[]): string => `
      <div class="settings-section-title ember-group-title">${t(titleKey)}</div>
      ${settingsCard()}${fields.map(renderField).join(settingsItemDivider())}</div>`;

    panel.innerHTML = `
      <section class="ember-settings-scene" aria-hidden="true">
        <svg viewBox="0 0 900 172" preserveAspectRatio="xMidYMid slice">
          <g fill="none" stroke="currentColor" stroke-width="1" opacity=".24">
            <path d="M-40 139C95 62 167 166 292 92s201-31 292 12 182 22 356-67"/>
            <path d="M-30 153C101 78 177 178 302 105s198-30 286 12 181 24 350-57"/>
            <path d="M-20 166C110 94 184 190 312 119s194-29 280 11 181 25 342-47"/>
            <path d="M492-20c-38 46-35 88 8 126s47 76 8 116"/>
            <path d="M514-20c-38 46-35 88 8 126s47 76 8 116"/>
            <path d="M536-20c-38 46-35 88 8 126s47 76 8 116"/>
          </g>
          <g fill="currentColor" opacity=".38">
            <circle cx="724" cy="45" r="2"/><circle cx="746" cy="67" r="1.4"/>
            <circle cx="694" cy="76" r="1.2"/><circle cx="152" cy="42" r="1.5"/>
          </g>
          <g transform="translate(742 88)" opacity=".34">
            <circle r="31" fill="none" stroke="currentColor"/>
            <circle r="22" fill="none" stroke="currentColor" stroke-dasharray="2 7"/>
            <circle r="5" fill="none" stroke="currentColor"/>
          </g>
        </svg>
        <div class="ember-scene-label">For You.</div>
      </section>
      <section class="ember-id-card" aria-label="Ember">
        <div class="ember-id-main">
          <div class="ember-id-avatar" aria-hidden="true">
            <svg viewBox="0 0 32 32" fill="none"><circle cx="11" cy="16" r="4.2" fill="currentColor"/><circle cx="21" cy="16" r="4.2" fill="currentColor"/><path d="M15.2 16h1.6" stroke="var(--bg-primary)" stroke-width="1.5"/></svg>
          </div>
          <div class="ember-id-heading">
            <div class="ember-id-name-row">
              <h1 class="ember-id-name">Ember</h1>
              <span class="ember-id-state">
                <span class="ember-status-light" id="ember-status-light" data-state="waiting" role="status" aria-label="${t("settings.emberLightWaiting")}" title="${t("settings.emberLightWaiting")}"></span>
              </span>
            </div>
          </div>
          <div class="ember-id-actions">
            <button type="button" class="btn-add-model-top" id="ember-open-workbench">
              ${lucideIcon("external-link")}<span>${t("settings.emberOpenWorkbench")}</span>
            </button>
          </div>
        </div>
        <div class="ember-id-stats">
          <div class="ember-id-stat"><span>${t("ember.statLongTerm")}</span><b id="ember-stat-long-term">—</b></div>
          <div class="ember-id-stat"><span>${t("ember.statBuffer")}</span><b id="ember-stat-buffer">—</b></div>
          <div class="ember-id-stat"><span>${t("ember.statPending")}</span><b id="ember-stat-pending">—</b></div>
          <div class="ember-id-stat"><span>${t("settings.emberStatAutonomy")}</span><b id="ember-stat-autonomy">—</b></div>
        </div>
      </section>
      <div class="settings-section-title ember-group-title">${t("settings.emberGroupContent")}</div>
      ${settingsCard()}
        ${managementRow("evo-directives-open", "settings.evolutionDirectives", "settings.evolutionDirectivesDesc")}
        ${settingsItemDivider()}
        ${managementRow("evo-graph-open", "settings.memoryGraph", "settings.memoryGraphDesc")}
        ${settingsItemDivider()}
        ${managementRow("evo-evograph-open", "settings.evolutionGraph", "settings.evolutionGraphDesc")}
      </div>
      ${groups.map((group) => groupHtml(group.titleKey, group.fields)).join("")}
      <div class="settings-section-title ember-group-title">${t("settings.evolutionGrowth")}</div>
      ${settingsCard()}<div id="evo-growth-body" class="ember-growth-body">${t("settings.evolutionGrowthEmpty")}</div></div>`;

    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: panel });
    }

    updateEmberAutonomySummary(panel, cfg);
    panel.querySelector("#ember-open-workbench")?.addEventListener("click", () => {
      window.dispatchEvent(new CustomEvent("open-ember-overlay"));
    });
    panel.querySelector("#evo-graph-open")?.addEventListener("click", () => this._openMemoryEditor());
    panel.querySelector("#evo-evograph-open")?.addEventListener("click", () => this._openEvolutionEditor());
    panel.querySelector("#evo-directives-open")?.addEventListener("click", () => this._openDirectivesEditor());

    panel.querySelectorAll<HTMLInputElement>("[data-ember-toggle]").forEach((input) => {
      input.addEventListener("change", () => {
        const key = input.dataset.emberToggle || "";
        this._evolutionConfig[key] = input.checked;
        this._saveEvolutionConfig(key, input.checked);
        updateEmberAutonomySummary(panel, this._evolutionConfig);
      });
    });

    for (const group of groups) {
      for (const field of group.fields) {
        if (field.kind !== "select") continue;
        const id = emberDropdownId(field.key);
        this.bindDropdown(id, (value: string) => {
          this._evolutionConfig[field.key] = value;
          this._saveEvolutionConfig(field.key, value);
          updateEmberAutonomySummary(panel, this._evolutionConfig);
        });
      }
    }

    let disposed = false;
    const refreshStatus = async (): Promise<void> => {
      if (disposed || !panel.classList.contains("active")) return;
      const status = await loadEmberStatus();
      if (disposed || !status) return;
      const engine = (status.engine || {}) as Record<string, any>;
      const setNumber = (id: string, value: unknown): void => {
        const node = panel.querySelector(`#${id}`);
        if (node) node.textContent = String(Number(value) || 0);
      };
      setNumber("ember-stat-long-term", engine.long_term);
      setNumber("ember-stat-buffer", engine.buffer);
      setNumber("ember-stat-pending", engine.arbitration_pending ?? status.pending_tasks?.length);
      const budget = panel.querySelector<HTMLElement>("#ember-stat-autonomy");
      if (budget) {
        // "Autonomy ran N times today" must survive a restart: the governor's
        // work log is persisted, while the in-memory rolling budget resets
        // with the process -- so count today's logged runs and keep the
        // budget counter only as a lower-bound fallback.
        const dayStart = new Date();
        dayStart.setHours(0, 0, 0, 0);
        const runsToday = (status.governor?.runs || []).filter(
          (run) => Number(run?.at || 0) * 1000 >= dayStart.getTime(),
        ).length;
        const spent = Math.max(runsToday, Number(engine.proactive?.budget_spent_today || 0));
        budget.dataset.spent = String(spent);
        updateEmberAutonomySummary(panel, this._evolutionConfig);
      }
      updateEmberStatusLight(panel, status);
    };
    void refreshStatus();
    const statusTimer = window.setInterval(() => void refreshStatus(), 10_000);
    const observer = new MutationObserver(() => {
      if (!panel.classList.contains("active")) {
        disposed = true;
        window.clearInterval(statusTimer);
        observer.disconnect();
      }
    });
    observer.observe(panel, { attributes: true, attributeFilter: ["class"] });

    void this._loadEvolutionConfig(panel);
    void this._loadEvolutionGrowth(panel);
  }

/**
 * Paint the growth card from `/evolution/snapshot`.
 *
 * The card plots `belief_flow`: real belief movement (confidence-history
 * deltas) and recalls over the last 14 local days.  It deliberately does not
 * plot a synthetic "score", so the user can see what actually changed.
 */
export async function _loadEvolutionGrowthImpl(this: any, panel: HTMLElement): Promise<void> {
    const body = panel.querySelector("#evo-growth-body") as HTMLElement | null;
    if (!body) return;
    try {
      const res = await window.electronAPI?.adminFetch("/evolution/snapshot");
      if (!res?.ok || !res.body) {
        body.innerHTML = `<div class="ember-growth-empty">${t("settings.evolutionSnapshotUnavailable")}</div>`;
        return;
      }
      const snap = JSON.parse(res.body);
      body.innerHTML = _beliefCard(snap?.belief_flow);
    } catch {
      body.innerHTML = `<div class="ember-growth-empty">${t("settings.evolutionSnapshotUnavailable")}</div>`;
    }
  }

/** Fetch the shared evolution config and reconcile every registered row. */
export async function _loadEvolutionConfigImpl(this: any, panel: HTMLElement): Promise<void> {
    try {
      const res = await window.electronAPI?.adminFetch("/evolution/config");
      if (!res?.ok || !res.body) return;
      const cfg = JSON.parse(res.body);
      if (!cfg || typeof cfg !== "object") return;
      this._evolutionConfig = { ...this._evolutionConfig, ...cfg };
      for (const input of panel.querySelectorAll<HTMLInputElement>("[data-ember-toggle]")) {
        const key = input.dataset.emberToggle || "";
        if (key in cfg) input.checked = cfg[key] !== false;
      }
      for (const [id, options] of emberDropdownOptions) {
        const key = emberDropdownKeys.get(id) || "";
        const wrap = panel.querySelector(`#${id}-wrap`);
        if (!wrap) continue;
        const value = String(cfg[key] ?? "");
        const current = withCurrentOption(options, value);
        wrap.outerHTML = this.renderDropdown(id, current, value, () => {});
      }
      if (typeof (window as any).lucide !== "undefined") {
        (window as any).lucide.createIcons({ root: panel });
      }
      // Re-bind after replacing the dropdown wrappers with fresh markup.
      for (const [id] of emberDropdownOptions) {
        const key = emberDropdownKeys.get(id) || "";
        this.bindDropdown(id, (value: string) => {
          this._evolutionConfig[key] = value;
          this._saveEvolutionConfig(key, value);
          updateEmberAutonomySummary(panel, this._evolutionConfig);
        });
      }
      updateEmberAutonomySummary(panel, this._evolutionConfig);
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

/** Merge-write one evolution key through the admin endpoint. */
export function _saveEvolutionConfigImpl(this: any, key: string, value: unknown): void {
    const qs = `${encodeURIComponent(key)}=${encodeURIComponent(String(value))}`;
    void window.electronAPI?.adminFetch(`/evolution/config?${qs}`);
  }

/** The evolution-graph editor card: the memory corpus's evolution rendered
 * by the same relationship-graph control as the memory graph (radial
 * layout, draggable nodes, pan/zoom, unified hover popover) — supersede
 * lineage draws as the control's own "supersedes" relation styling,
 * autonomy origins reuse the dashed candidate ring. Fed from the cached
 * `/evolution/tree` payload (prefetched on panel load) so it paints
 * instantly; a node click opens the evolution-trace sub-page, the top-bar
 * arrow returns to the graph. Opened from the self-evolution panel's
 * evolution-graph row. */
export function _openEvolutionEditorImpl(this: any): void {
    // Same editor-card pattern as the memory graph: graph view + a trace
    // sub-page, one exit (top-bar back arrow), capture-phase routing.  No
    // fetch modal -- the card paints instantly from the cached tree
    // (prefetched when the settings panel loads) and refreshes in the
    // background through the control's structural-diff update.
    const bodyHtml = `<style>
      #evo-graph-host .evo-node { cursor: pointer; }
      #evo-graph-host .evo-node:hover .evo-dot { stroke: var(--text-primary,#fff); stroke-width: 1.6; }
      #evo-graph-host .evo-node.selected .evo-dot { stroke: var(--text-primary,#fff); stroke-width: 2; }
      #evo-trace-view .evo-chip { display:inline-block; padding:1px 8px; margin:2px 4px 2px 0; border-radius:999px; background:var(--border); font-size:11px; }
    </style><div style="flex:1 1 auto;min-height:0;display:flex;flex-direction:column">
      <div id="evo-graph-view" style="position:relative;flex:1 1 auto;min-height:0">
        <div id="evo-graph-host" style="position:absolute;inset:0"></div>
      </div>
      <div id="evo-trace-view" style="display:none;flex-direction:column;flex:1 1 auto;min-height:0;overflow:auto;padding:6px 8px"></div>
    </div>`;
    const { overlay, close } = this._showFormDialog(t("settings.ember"), bodyHtml, true, { footer: "none" });
    const body = overlay.querySelector(".toast-dialog > .dialog-body") as HTMLElement | null;
    body?.classList.add("md-reader");

    const graphView = overlay.querySelector("#evo-graph-view") as HTMLElement;
    const traceView = overlay.querySelector("#evo-trace-view") as HTMLElement;
    const titleEl = overlay.querySelector(".panel-editor-title-text") as HTMLElement | null;
    let inTrace = false;

    const showGraphView = (): void => {
      traceView.style.display = "none";
      traceView.innerHTML = "";
      graphView.style.display = "";
      if (titleEl) titleEl.textContent = t("settings.ember");
      inTrace = false;
    };
    const showTraceView = (node: Record<string, any>): void => {
      graphView.style.display = "none";
      traceView.style.display = "flex";
      // No in-panel header here: the editor card's own top bar already
      // carries the back arrow and the trace title -- adding a second row
      // with a close button just duplicated the exit.
      traceView.innerHTML = `<div id="evo-trace-body"></div>`;
      this._renderEvolutionTrace(traceView.querySelector("#evo-trace-body") as HTMLElement, node);
      if (titleEl) titleEl.textContent = `${t("settings.evolutionTrace")} : ${String(node.title ?? "")}`;
      inTrace = true;
      if (typeof (window as any).lucide !== "undefined") {
        (window as any).lucide.createIcons({ root: traceView });
      }
    };

    // Capture-phase routing while the trace is open: the top-bar arrow
    // means "back to the graph" and must not close the editor card (the
    // exact two-level pattern of the memory editor).
    overlay.addEventListener("click", (e: MouseEvent) => {
      if (!inTrace) return;
      if ((e.target as HTMLElement).closest(".panel-editor-back")) {
        e.stopPropagation();
        e.preventDefault();
        showGraphView();
      }
    }, true);

    const host = overlay.querySelector("#evo-graph-host") as HTMLElement | null;
    if (!host) {
      close();
      return;
    }

    // Node-type accents -- the same palette family as the memory graph, so
    // the two surfaces read as one design system.  These are *categories*,
    // not statuses: a fixed hue per memory type, deliberately independent of
    // the success/warning/info/error vocabulary (which the origin badges use).
    const TYPE_COLORS: Record<string, string> = {
      preference: "#c084fc",
      decision: "#10b981",
      fact: "#6c8cff",
      lesson: "#f59e0b",
      entity: "#ec4899",
      episode: "#64748b",
    };

    // Evolution as a forward-flowing fabric: time runs left -> right, every
    // memory floats on a staggered band so labels never collide, and the
    // store's typed links (supersede lineage plus mentions / co_occurs /
    // contradicts and the rest) draw as the connecting lines — the same
    // relations the memory graph connects with. No decorative axis: the
    // connections are the data.
    const renderGraph = (nodes: Array<Record<string, any>>, edges: Array<Record<string, any>>): string => {
      const byId = new Map(nodes.map((n) => [String(n.id), n]));
      const ordered = [...nodes].sort((a, b) => (a.created_at || 0) - (b.created_at || 0));
      const parentsOf = new Map<string, string[]>();
      for (const e of edges) {
        const f = String(e?.from || "");
        const to = String(e?.to || "");
        if (!f || !to || f === to || !byId.has(f) || !byId.has(to)) continue;
        const lst = parentsOf.get(to) || [];
        lst.push(f);
        parentsOf.set(to, lst);
      }

      const PAD_L = 30;
      const PAD_R = 40;
      const CY = 200; // the flow's centre line
      const BANDS = [-84, -42, 0, 42, 84];
      const H = 400; // head-room for the long-edge arcs' bows
      // Compact flow: ~56px per slot.  Five staggered bands keep equal-
      // height neighbours five slots apart, so short labels never collide
      // even at this density.
      const spanX = Math.max(560, ordered.length * 56, (host.clientWidth || 900) - PAD_L - PAD_R);
      const slot = ordered.length > 1 ? spanX / (ordered.length - 1) : 0;
      const xOf = new Map<string, number>();
      const yOf = new Map<string, number>();
      ordered.forEach((n, i) => {
        const id = String(n.id);
        xOf.set(id, PAD_L + i * slot);
        yOf.set(id, CY + BANDS[(i * 2) % BANDS.length]);
      });

      // The connections: supersede lineage keeps its arrows and dims dead
      // ends; the store's other typed relations draw as thin quiet threads.
      // The bow scales with the edge span and bends away from the flow's
      // centre, so two same-band nodes far apart always draw as a clear arc
      // rather than a flat horizontal line.
      const curves: string[] = [];
      for (const e of edges) {
        const f = String(e?.from || "");
        const to = String(e?.to || "");
        const px = xOf.get(f);
        const py = yOf.get(f);
        const cx = xOf.get(to);
        const cy = yOf.get(to);
        if (px === undefined || py === undefined || cx === undefined || cy === undefined || cx === px) continue;
        const kind = String(e?.kind || "");
        const isSupersede = kind === "supersede";
        const dead = isSupersede && (!!byId.get(f)?.superseded || !!byId.get(to)?.superseded);
        const span = cx - px;
        const dir = (py + cy) / 2 <= CY ? -1 : 1; // bow outward, away from the centre
        const bow = Math.min(120, span * 0.4 + 24);
        curves.push(
          `<path d="M ${px} ${py} C ${px + span * 0.3} ${py + dir * bow}, ${px + span * 0.7} ${cy + dir * bow}, ${cx} ${cy}" fill="none" stroke="var(--text-secondary,var(--border))" stroke-width="${isSupersede ? 1.5 : 0.8}"${dead ? ' stroke-dasharray="4 4" opacity=".3"' : isSupersede ? ' opacity=".7" marker-end="url(#evo-arrow)"' : ' opacity=".28"'}/>`,
        );
      }

      // Node marks: type-coloured dot (ringed when it merged 2+ beliefs),
      // origin badge (blue = machine-initiated autonomy, violet = the
      // dream's distillations), label on the outward side, thin confidence
      // bar.  Hover text rides the unified tooltip.
      const marks = ordered.map((n) => {
        const id = String(n.id);
        const x = xOf.get(id)!;
        const y = yOf.get(id)!;
        const dead = !!n.superseded;
        const deg = parentsOf.get(id)?.length || 0;
        const color = TYPE_COLORS[String(n.type || "")] || "var(--text-secondary,var(--border))";
        const title = String(n.title ?? "—");
        const full = isDemoMode() ? demoItemName("Memory", id || title) : title;
        const name = full.length > 14 ? `${full.slice(0, 13)}…` : full;
        const conf = Math.max(0, Math.min(1, Number(n.confidence || 0)));
        const fill = dead ? "var(--text-muted)" : "var(--text-primary,currentColor)";
        const deco = dead ? ' text-decoration="line-through"' : "";
        const above = y < CY; // label on the outward side
        const textY = above ? y - 16 : y + 20;
        const barY = above ? y - 7 : y + 9;
        const mergeRing = deg > 1
          ? `<circle cx="${x}" cy="${y}" r="7.5" fill="none" stroke="${color}" stroke-width="1.2" opacity=".75"/>`
          : "";
        // Origin badge: info = machine-initiated autonomy, violet = the
        // dream's consolidation (a category accent, not a status -- no
        // semantic token), success = explicit user-guided evolution.
        const origin = String(n.origin || "");
        const originBadge = origin === "autonomy"
          ? `<circle cx="${x - 7}" cy="${y - 6}" r="2.6" fill="var(--info)" opacity=".95"/>`
          : origin.startsWith("dream")
            ? `<circle cx="${x - 7}" cy="${y - 6}" r="2.6" fill="#a78bfa" opacity=".95"/>`
            : origin === "explicit_suggestion"
              ? `<circle cx="${x - 7}" cy="${y - 6}" r="2.6" fill="var(--success)" opacity=".95"/>`
              : "";
        const bar = dead
          ? ""
          : `<rect x="${x + 9}" y="${barY}" width="${Math.max(2, Math.round(46 * conf))}" height="2.5" rx="1.25" fill="${color}" opacity=".8"/>`;
        return `<g class="evo-node" data-node-id="${this.esc(id)}">${mergeRing}<circle class="evo-dot" cx="${x}" cy="${y}" r="3.6" fill="${dead ? "var(--text-muted)" : color}"${dead ? ' opacity=".55"' : ""}/>${originBadge}<text x="${x + 9}" y="${textY}" font-size="11.5" font-weight="560" fill="${fill}"${deco}>${this.esc(name)}</text>${bar}</g>`;
      }).join("");

      const width = Math.ceil(PAD_L + spanX + PAD_R);
      return `<svg width="${width}" height="${H}" viewBox="0 0 ${width} ${H}" style="display:block">
        <defs><marker id="evo-arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0,0 L8,4 L0,8 z" fill="var(--text-secondary,var(--border))" opacity=".7"/></marker></defs>
        ${curves}${marks}</svg>`;
    };

    // Paint from the prefetched cache first (instant), then refresh.
    let selectedId = "";
    let graphNodes = new Map<string, Record<string, any>>();
    const paint = (payload: { nodes?: Array<Record<string, any>>; edges?: Array<Record<string, any>> }): void => {
      const raw = Array.isArray(payload?.nodes) ? payload.nodes : [];
      const rawEdges = Array.isArray(payload?.edges) ? payload.edges : [];
      graphNodes = new Map(raw.map((n) => [String(n.id), n]));
      const prev = host.querySelector<HTMLElement>("#evo-tree-scroll");
      const keepTop = prev?.scrollTop || 0;
      host.innerHTML = `<div id="evo-tree-scroll" style="position:absolute;inset:0;overflow:auto">${renderGraph(raw, rawEdges)}</div>`;
      const scroller = host.querySelector<HTMLElement>("#evo-tree-scroll");
      if (scroller) {
        // Left-drag pans the canvas (standard grab behaviour): press on
        // empty canvas, move, release.  A drag that moved > 4px swallows
        // the click so panning never opens a node's trace.
        let dragging = false;
        let moved = 0;
        let sx = 0;
        let sy = 0;
        let sl = 0;
        let st = 0;
        scroller.style.cursor = "grab";
        scroller.addEventListener("pointerdown", (ev) => {
          if (ev.button !== 0 || (ev.target as Element).closest?.(".evo-node")) return;
          dragging = true;
          moved = 0;
          sx = ev.clientX;
          sy = ev.clientY;
          sl = scroller.scrollLeft;
          st = scroller.scrollTop;
          scroller.style.cursor = "grabbing";
          scroller.setPointerCapture(ev.pointerId);
        });
        scroller.addEventListener("pointermove", (ev) => {
          if (!dragging) return;
          const dx = ev.clientX - sx;
          const dy = ev.clientY - sy;
          moved = Math.max(moved, Math.abs(dx) + Math.abs(dy));
          scroller.scrollLeft = sl - dx;
          scroller.scrollTop = st - dy;
        });
        const endDrag = (): void => {
          dragging = false;
          scroller.style.cursor = "grab";
        };
        scroller.addEventListener("pointerup", endDrag);
        scroller.addEventListener("pointercancel", endDrag);
        scroller.addEventListener("click", (ev) => {
          if (moved > 4) {
            ev.stopPropagation();
            ev.preventDefault();
            moved = 0;
          }
        }, true);
        // Wheel: vertical wheel scrolls the flow horizontally (the graph
        // is wider than tall), shift+wheel stays native.
        scroller.addEventListener("wheel", (ev) => {
          if (ev.shiftKey || Math.abs(ev.deltaX) > Math.abs(ev.deltaY)) return;
          ev.preventDefault();
          scroller.scrollLeft += ev.deltaY;
        }, { passive: false });
        const extra = scroller.clientHeight - scroller.scrollHeight;
        // Taller than the viewport: start mid-stream; shorter: center.
        if (extra > 0) scroller.style.paddingTop = `${Math.floor(extra / 2)}px`;
        else if (keepTop > 0) scroller.scrollTop = keepTop;
        else scroller.scrollTop = Math.max(0, Math.round(-extra / 2));
      }
      // Per-node hover (unified tooltip) and click bindings, attached
      // directly after every paint -- nothing can sit between a node and
      // its handler.
      scroller?.querySelectorAll<SVGGElement>("[data-node-id]").forEach((g) => {
        const id = g.getAttribute("data-node-id") || "";
        const n = graphNodes.get(id);
        if (!n) return;
        const conf = Math.round(Number(n.confidence || 0) * 100);
        const tip = [
          String(n.preview || n.title || ""),
          `v${n.version ?? 1} · ${conf}%` + (Number(n.merged || 0) > 0 ? ` · ×${n.merged}` : ""),
        ].filter(Boolean).join("\n");
        if (tip) g.setAttribute("data-tooltip", tip);
        if (id === selectedId) g.classList.add("selected");
        g.addEventListener("click", () => {
          selectedId = id;
          scroller.querySelectorAll(".evo-node.selected").forEach((el) => el.classList.remove("selected"));
          g.classList.add("selected");
          showTraceView(n);
        });
      });
      if (typeof (window as any).lucide !== "undefined") {
        (window as any).lucide.createIcons({ root: host });
      }
    };

    paint(this._evolutionTreeCache || { nodes: [], edges: [] });
    let lastLoad = 0;
    const refresh = async (): Promise<void> => {
      lastLoad = Date.now();
      try {
        const res = await window.electronAPI?.adminFetch("/evolution/tree");
        if (!res?.ok || !res.body) return;
        const data = JSON.parse(res.body);
        this._evolutionTreeCache = data; // next open paints instantly
        paint(data);
      } catch {
        /* keep the painted graph on a failed refresh */
      }
    };
    void refresh();
    // Live refresh: mirrored evolution events re-pull the graph, quiet-window
    // debounced so a chatty engine never repaints under the user's cursor.
    // The subscription removes itself once the card is gone.
    const unsub = subscribe((changed) => {
      if (!overlay.isConnected) {
        unsub();
        return;
      }
      if (changed.has("evolutionEvents") && Date.now() - lastLoad > 4000) void refresh();
    }, ["evolutionEvents"]);
  }

/** Render one node's evolution trace into the drawer panel: the timeline of
 * production (with the autonomy origin run when machine-initiated) ->
 * arbitration (admission signals + confidence moves) -> consolidation
 * (version + confidence + lineage) -> referencing (access counters).
 * Read-only projection of the node's own fields. */
export function _renderEvolutionTraceImpl(this: any, panel: HTMLElement, node: Record<string, any>): void {
    const esc = (v: unknown): string => this.esc(String(v ?? ""));
    const fmtTime = (ts: unknown): string => {
      const n = Number(ts);
      if (!Number.isFinite(n) || n <= 0) return "—";
      try { return new Date(n * 1000).toLocaleString(); } catch { return "—"; }
    };
    const row = (label: string, value: string): string =>
      `<div style="display:flex;gap:8px;font-size:12px;line-height:1.6"><span style="flex:0 0 auto;color:var(--text-muted)">${esc(label)}</span><span style="min-width:0;word-break:break-word">${value}</span></div>`;
    const stepTitle = (icon: string, label: string): string =>
      `<div style="display:flex;align-items:center;gap:6px;margin:10px 0 4px;font-size:12.5px;font-weight:600">${lucideIcon(icon, "lucide")}${esc(label)}</div>`;
    const reasons = Array.isArray(node.reasons) ? node.reasons.filter((r: unknown) => String(r).trim()) : [];
    const history = Array.isArray(node.history) ? node.history : [];
    const isAutonomy = String(node.origin || "") === "autonomy";
    const isDream = String(node.origin || "").startsWith("dream");
    const isGuided = String(node.origin || "") === "explicit_suggestion";

    const produce = `
      ${stepTitle("sprout", t("settings.evolutionTraceProduce"))}
      <div style="font-size:12.5px;font-weight:600;margin-bottom:4px;word-break:break-word">${esc(node.title || "—")}</div>
      <div style="font-size:12px;color:var(--text-muted);margin-bottom:6px;word-break:break-word">${esc(node.preview || "")}</div>
      ${row(t("settings.evolutionTraceProduce"), esc(fmtTime(node.created_at)))}
      ${isAutonomy || isDream || isGuided
        ? `${row(t("settings.evolutionTraceOriginRun"), `${esc(isAutonomy ? node.origin_run || "—" : String(node.origin || ""))}${isAutonomy ? ` · ${esc(node.origin_plan || "")}` : ""}`)}`
        : ""}
      ${!isAutonomy && !isDream && !isGuided && node.session_id ? row("session", esc(String(node.session_id).slice(0, 18))) : ""}
    `;
    const arbitrate = `
      ${stepTitle("scale", t("settings.evolutionTraceArbitrate"))}
      ${reasons.length
        ? `<div style="margin-bottom:4px">${reasons.map((r: unknown) => `<span class="evo-chip">${esc(r)}</span>`).join("")}</div>`
        : `<div style="font-size:12px;color:var(--text-muted)">—</div>`}
      ${history.length
        ? history.map((h: Record<string, any>) =>
            `<div style="font-size:12px;margin-top:4px;word-break:break-word">${esc(String(h?.reason || ""))} <span style="color:var(--text-muted)">→ ${Math.round(Number(h?.confidence || 0) * 100)}%</span></div>`,
          ).join("")
        : ""}
    `;
    const consolidate = `
      ${stepTitle("layers", t("settings.evolutionTraceConsolidate"))}
      ${row(t("settings.evolutionTraceVersion"), esc(`v${node.version ?? 1} · ${Math.round(Number(node.confidence || 0) * 100)}%`))}
      ${Number(node.merged || 0) > 0 ? row(t("settings.evolutionTraceMerged"), esc(String(node.merged))) : ""}
      ${node.superseded ? `<div style="font-size:12px;color:var(--text-muted)">superseded</div>` : ""}
    `;
    const referenced = `
      ${stepTitle("footprints", t("settings.evolutionTraceReferenced"))}
      ${row(t("settings.evolutionTraceCount"), esc(String(node.access_count ?? 0)))}
      ${row(t("settings.evolutionEvidenceConfirmed"), esc(String(node.confirmations ?? 0)))}
      ${row(t("settings.evolutionEvidenceContradicted"), esc(String(node.contradictions ?? 0)))}
      ${row(t("settings.evolutionEvidenceRetrieved"), esc(String(node.retrieval_hits ?? 0)))}
      ${row(t("settings.evolutionTraceReferenced"), esc(fmtTime(node.last_access)))}
    `;

    panel.style.display = "block";
    panel.innerHTML = `
      ${node.preview || node.title ? produce : `<div style="font-size:12px;color:var(--text-muted)">${esc(t("settings.evolutionTraceEmpty"))}</div>`}
      ${arbitrate}
      ${consolidate}
      ${referenced}
    `;
    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: panel });
    }
}
