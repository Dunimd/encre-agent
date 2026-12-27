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
 * Firmiana panel: the unified home of the Firmiana governor card, self-evolution
 * settings (growth, autonomy, designated-model, dream), environment awareness
 * toggles and the two graph editors (evolution and memory).  Every control
 * merge-writes through the backend's admin endpoint
 * (`/evolution/config`); the evolution-graph editor is a timeline SVG of the
 * memory corpus's supersede lineages fed from `/evolution/tree`, while the
 * memory graph editor opens the unchanged relationship-graph control.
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
  loadFirmianaStatus,
} from "../features/firmiana/firmiana.js";
import { subscribe, getState, showToast } from "../core/state.js";
import { modelProviderDisplayNameImpl } from "../app-model-selector.js";
import type { DropdownOption } from "../ui/dropdown.js";
import type { FirmianaAuthoritySnapshot, FirmianaStatusEvent } from "../core/types.js";
import { CoreProvider } from "../features/datacenter/provider.js";
import { TracePage } from "../features/datacenter/trace.js";
import { emptyState, lucideIcon, settingsCard, settingsItemDivider, settingsItemInfo, settingsItemRow, settingsItemControl } from "../ui/primitives.js";

function _escHtml(value: unknown): string {
  return String(value ?? "").replace(/[&<>"']/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c] || c
  ));
}

function _scopeLabel(scope: string): string {
  const key = `firmiana.scope${scope.charAt(0).toUpperCase()}${scope.slice(1)}`;
  return t(key);
}

/** Render the user-granted Firmiana capability ledger into the settings card. */
function renderFirmianaAuthority(panel: HTMLElement, authority?: FirmianaAuthoritySnapshot): void {
  const body = panel.querySelector<HTMLElement>("#firmiana-authority-body");
  if (!body) return;
  const scopes = authority?.scopes ?? [];
  if (!scopes.length) {
    body.innerHTML = `<div class="firmiana-muted">${t("firmiana.authorityEmpty")}</div>`;
    return;
  }
  body.innerHTML = scopes.map((item) => settingsItemRow(
    settingsItemInfo(_escHtml(_scopeLabel(item.scope)), _escHtml(item.description)),
    `${settingsItemControl()}<button type="button" class="btn-add-model-top"
      data-firmiana-grant-scope="${_escHtml(item.scope)}"
      data-firmiana-granted="${item.granted ? "1" : "0"}">
      ${item.granted ? t("firmiana.revoke") : t("firmiana.grant")}
    </button></div>`,
  )).join(settingsItemDivider());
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
  dream_distill: "settings.evolutionOriginDream",
  dream_curate: "settings.evolutionOriginDream",
  dream: "settings.evolutionOriginDream",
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

type FirmianaConfigValue = string | number | boolean;

interface FirmianaField {
  key: string;
  titleKey: string;
  descKey: string;
  kind: "bool" | "select";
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
  autonomy_enabled: true,
  autonomy_daily_budget: 6,
  autonomy_quiet_start: 0,
  autonomy_quiet_end: 7,
  autonomy_idle_after: 1800,
  autonomy_max_turns: 8,
  autonomy_tick: 600,
  evolution_model: "",
  dream_min_interval_hours: 6,
  autonomy_tool_mode: "off",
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

/** The model id an entry stores (`evolution_model` is persisted by id). */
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
  updateFirmianaAutonomySummary(panel, ctx._evolutionConfig);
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
  // A zero cap does not mean "nothing spent yet": it stops autonomy outright
  // (``RollingBudget.allows`` refuses every run at cap <= 0), so the
  // denominator says so instead of rendering a misleading "0".
  const capLabel = cap > 0 ? String(cap) : t("settings.firmianaUnitPaused");
  budget.innerHTML = `${spent}<small> / ${capLabel}</small>`;
}

export function renderFirmianaPanelImpl(this: any): void {
    const panel = this.panels.firmiana as HTMLElement;
    const cfg = { ...FIRMIANA_CONFIG_DEFAULTS, ...this._evolutionConfig } as Record<string, any>;
    const hourLabel = (value: string): string => `${String(Number(value) || 0).padStart(2, "0")}:00`;
    const hourOptions: ValueOptions = withLabelFor(
      Array.from({ length: 24 }, (_, hour) => ({ id: String(hour), label: hourLabel(String(hour)) })),
      hourLabel,
    );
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
    const storedModel = String(cfg.evolution_model ?? "");
    if (defaultModelId && (!storedModel || !firmianaModelOptionId(storedModel))) {
      cfg.evolution_model = defaultModelId;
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
    const budgetOptions: ValueOptions = numbered([1, 3, 6, 10, 20, 48], "settings.firmianaUnitRuns");
    budgetOptions.unshift({ id: "0", label: t("settings.firmianaUnitPaused") });

    const boolField = (key: string, titleKey: string, descKey: string): FirmianaField => ({
      key, titleKey, descKey, kind: "bool", options: [],
    });
    const selectField = (
      key: string, titleKey: string, descKey: string, options: ValueOptions, pairKey?: string,
      map?: Pick<FirmianaField, "toOptionId" | "fromOptionId">,
    ): FirmianaField => ({ key, titleKey, descKey, kind: "select", options, pairKey, ...map });

    // The model picker sits at the very top of the settings body: which model
    // runs Firmiana is the first decision, ahead of the content shortcuts.
    const modelGroup: { titleKey: string; fields: FirmianaField[] } = {
      titleKey: "settings.firmianaGroupModels",
      fields: [
        selectField("evolution_model", "settings.evolutionModel", "settings.evolutionModelDesc", modelOptions,
          undefined, { toOptionId: firmianaModelOptionId, fromOptionId: firmianaModelIdAt }),
      ],
    };
    const groups: Array<{ titleKey: string; fields: FirmianaField[] }> = [
      {
        titleKey: "settings.firmianaGroupAutonomy",
        fields: [
          boolField("autonomy_enabled", "settings.evolutionAutonomy", "settings.evolutionAutonomyDesc"),
          selectField("autonomy_daily_budget", "settings.evolutionAutonomyBudget", "settings.evolutionAutonomyBudgetDesc",
            budgetOptions),
          selectField("autonomy_idle_after", "settings.firmianaIdleAfter", "settings.firmianaIdleAfterDesc",
            duration([
              [300, unit("settings.firmianaUnitMinutes", 5)],
              [900, unit("settings.firmianaUnitMinutes", 15)],
              [1800, unit("settings.firmianaUnitMinutes", 30)],
              [3600, unit("settings.firmianaUnitHours", 1)],
              [7200, unit("settings.firmianaUnitHours", 2)],
              [21600, unit("settings.firmianaUnitHours", 6)],
            ])),
          selectField("autonomy_quiet_start", "settings.evolutionAutonomyQuiet", "settings.evolutionAutonomyQuietDesc", hourOptions, "autonomy_quiet_end"),
          selectField("autonomy_max_turns", "settings.firmianaMaxTurns", "settings.firmianaMaxTurnsDesc",
            numbered([4, 8, 12, 20, 32], "settings.firmianaUnitTurns")),
          selectField("autonomy_tick", "settings.firmianaTick", "settings.firmianaTickDesc",
            duration([
              [30, unit("settings.firmianaUnitSeconds", 30)],
              [60, unit("settings.firmianaUnitMinutes", 1)],
              [300, unit("settings.firmianaUnitMinutes", 5)],
              [600, unit("settings.firmianaUnitMinutes", 10)],
              [1800, unit("settings.firmianaUnitMinutes", 30)],
              [3600, unit("settings.firmianaUnitHours", 1)],
            ])),
          selectField("dream_min_interval_hours", "settings.firmianaDreamInterval", "settings.firmianaDreamIntervalDesc",
            numbered([0.5, 3, 6, 12, 24, 168], "settings.firmianaUnitHours")),
          selectField("autonomy_tool_mode", "settings.firmianaDreamTools", "settings.firmianaDreamToolsDesc", [
            { id: "off", label: t("settings.firmianaUnitNone") },
            { id: "readonly", label: t("settings.firmianaToolReadonly") },
            { id: "write", label: t("settings.firmianaToolWrite") },
          ]),
          selectField("autonomy_tool_budget", "settings.firmianaDreamToolBudget", "settings.firmianaDreamToolBudgetDesc",
            numbered([0, 6, 12, 24, 48, 100, 200], "settings.firmianaUnitCalls")),
        ],
      },
      {
        titleKey: "settings.firmianaGroupSenses",
        fields: [
          boolField("env_app_scan", "settings.evolutionEnvApp", "settings.evolutionEnvAppDesc"),
          boolField("env_file_scan", "settings.evolutionEnvFile", "settings.evolutionEnvFileDesc"),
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

    const groupExtra: Record<string, string> = {
      "settings.firmianaGroupSenses": `${settingsItemDivider()}${settingsItemRow(settingsItemInfo(t("firmiana.authorityTitle")), "")}${settingsItemDivider()}<div id="firmiana-authority-body" class="firmiana-authority-body"></div>`,
    };
    const groupHtml = (titleKey: string, fields: FirmianaField[]): string => `
      <div class="settings-section-title firmiana-group-title">${t(titleKey)}</div>
      ${settingsCard()}${fields.map(renderField).join(settingsItemDivider())}${groupExtra[titleKey] || ""}</div>`;

    panel.innerHTML = `
      <section class="firmiana-settings-scene" aria-hidden="true">
        <div class="firmiana-scene-glass"></div>
        <svg viewBox="0 0 900 172" preserveAspectRatio="xMidYMid slice">
          <g class="firmiana-scene-currents" fill="none" stroke="currentColor" stroke-linecap="round">
            <path d="M-40 138C96 64 170 166 294 94s200-30 290 12 180 22 356-64"/>
            <path d="M-30 152C102 80 180 178 304 107s197-29 284 12 179 24 350-54"/>
            <path d="M-20 165C110 96 188 190 314 121s193-28 278 11 179 25 342-44"/>
            <path d="M46 112C166 72 246 122 352 90s188-18 268 4" opacity=".5"/>
          </g>
          <g class="firmiana-scene-arcs" fill="none" stroke="currentColor" stroke-linecap="round">
            <path d="M498-18c-36 44-33 85 8 121s44 73 7 86"/>
            <path d="M520-18c-36 44-33 85 8 121s44 73 7 86"/>
            <path d="M542-18c-36 44-33 85 8 121s44 73 7 86"/>
            <path d="M564-18c-34 42-31 81 8 115s42 70 8 84" opacity=".55"/>
          </g>
          <g class="firmiana-scene-orbit" transform="translate(742 86)" fill="none" stroke="currentColor">
            <circle r="32"/>
            <circle r="22" class="firmiana-scene-orbit-dash"/>
            <circle r="5" class="firmiana-scene-orbit-core"/>
            <path d="M-45 14a46 46 0 0 1 70-52" class="firmiana-scene-orbit-arc"/>
          </g>
          <g class="firmiana-scene-motes" fill="currentColor">
            <circle cx="700" cy="46" r="1.8"/><circle cx="728" cy="66" r="1.2"/>
            <circle cx="678" cy="78" r="1.4"/><circle cx="162" cy="44" r="1.5"/>
            <circle cx="610" cy="98" r="1.1"/>
          </g>
        </svg>
      </section>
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
      ${groupHtml(modelGroup.titleKey, modelGroup.fields)}
      <div class="settings-section-title firmiana-group-title">${t("settings.firmianaGroupContent")}</div>
      ${settingsCard()}
        ${managementRow("evo-graph-open", "settings.memoryGraph", "settings.memoryGraphDesc")}
        ${settingsItemDivider()}
        ${managementRow("evo-evograph-open", "settings.evolutionGraph", "settings.evolutionGraphDesc")}
      </div>
      ${groups.map((group) => groupHtml(group.titleKey, group.fields)).join("")}`;

    if (typeof (window as any).lucide !== "undefined") {
      (window as any).lucide.createIcons({ root: panel });
    }

    updateFirmianaAutonomySummary(panel, cfg);
    panel.querySelector("#firmiana-open-workbench")?.addEventListener("click", () => {
      window.dispatchEvent(new CustomEvent("open-firmiana-overlay"));
    });
    panel.querySelector("#firmiana-authority-body")?.addEventListener("click", async (ev) => {
      const btn = (ev.target as HTMLElement).closest<HTMLButtonElement>("[data-firmiana-grant-scope]");
      if (!btn) return;
      const scope = btn.dataset.firmianaGrantScope || "";
      const granted = btn.dataset.firmianaGranted === "1";
      if (!scope) return;
      btn.disabled = true;
      await authorizeFirmiana(scope, !granted, "settings toggle");
      const status = await loadFirmianaStatus();
      if (status) renderFirmianaAuthority(panel, status.authority);
    });
    panel.querySelector("#evo-graph-open")?.addEventListener("click", () => this._openMemoryEditor());
    panel.querySelector("#evo-evograph-open")?.addEventListener("click", () => this._openEvolutionEditor());

    panel.querySelectorAll<HTMLInputElement>("[data-firmiana-toggle]").forEach((input) => {
      input.addEventListener("change", async () => {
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
      });
    });

    for (const group of [modelGroup, ...groups]) {
      for (const field of group.fields) {
        if (field.kind !== "select") continue;
        bindEvolutionSelect(firmianaDropdownId(field.key), field.key);
      }
    }

    let disposed = false;
    const refreshStatus = async (): Promise<void> => {
      if (disposed) return;
      const status = await loadFirmianaStatus();
      if (disposed || !status) return;
      const engine = (status.engine || {}) as Record<string, any>;
      // A store that could not decrypt its layer files reports zero entries;
      // showing that as "0" would claim the agent remembers nothing when the
      // truth is "unknown", so those counters render the em dash instead.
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
        // The governor computes today's autonomy count on the backend from
        // its persisted work log using the local calendar day, so the panel
        // never mixes in yesterday's rolling-window budget.
        budget.dataset.spent = String(Number(status.governor?.autonomy_runs_today) || 0);
        updateFirmianaAutonomySummary(panel, this._evolutionConfig);
      }
      renderFirmianaAuthority(panel, status.authority);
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
      const currentModel = String(this._evolutionConfig.evolution_model ?? "");
      if (fallbackModel && (!currentModel || !firmianaModelOptionId(currentModel))) {
        this._evolutionConfig.evolution_model = fallbackModel;
        cfg.evolution_model = fallbackModel;
        void this._saveEvolutionConfig("evolution_model", fallbackModel);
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

/** The unified work-log editor: Firmiana work log, growth overview,
 * per-run session trace and the memory evolution trace in one dialog.
 * Fed from `/evolution/tree` (prefetched on panel load so the first paint is
 * instant); the top-bar arrow returns to the graph from a sub-view. Opened
 * from the Firmiana panel's evolution-graph row. */
export function _openEvolutionEditorImpl(this: any): void {
    const esc = (v: unknown): string => this.esc(String(v ?? ""));
    const bodyHtml = `<div id="evo-root" class="evo-root">
      <div id="evo-growth-host"></div>
      <div id="evo-graph-view"><div id="evo-run-timeline" class="evo-timeline"></div></div>
      <div id="evo-trace-view" hidden></div>
      <div id="evo-session-view" hidden></div>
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
    const isDream = origin.startsWith("dream");
    const isGuided = origin === "explicit_suggestion";
    const confidence = `${Math.round(Number(node.confidence || 0) * 100)}%`;
    const version = `v${node.version ?? 1}`;

    const produceRows = [
      kv(t("settings.evolutionTraceCreated"), esc(fmtTime(node.created_at))),
      isAutonomy || isDream || isGuided
        ? kv(t("settings.evolutionTraceOriginRun"), esc(_originLabel(origin)))
        : "",
      isAutonomy && node.origin_plan ? kv(t("settings.evolutionTracePlan"), esc(String(node.origin_plan))) : "",
      isAutonomy && node.origin_run ? kv(t("settings.evolutionTraceSession"), esc(String(node.origin_run))) : "",
      !isAutonomy && !isDream && !isGuided && node.session_id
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
