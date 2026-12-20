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
 * Usage statistics panel: aggregated session usage — the metrics row, the
 * model / channel daily grouping (Chart.js stacked bars + legend), the
 * activity heatmap, the SVG line / donut / tool-bar charts, and the date
 * and number formatting helpers they share.
 *
 * Every function receives the settings panel instance as `this` and reads
 * its usage state fields (`_usageGroupBy`, `_usageBarChart`,
 * `_lastUsageStatsRendered`, …) plus its shared helpers (escaping) from it.
 */
import { getState } from "../core/state.js";
import { send } from "../core/ws.js";
import type { UsageStatsSessionEntry } from "../core/types.js";
import { t, getLocale, getIntlLocale } from "../features/i18n.js";
import { isDemoMode, demoModelName } from "../features/demo_mode.js";
import { lucideIcon, emptyState, spinnerHtml } from "../ui/primitives.js";
import { isDataLoading } from "../core/data-load.js";
import { showTooltipAt, hideTooltip } from "../ui/tooltip.js";
import { TransitionHelper } from "../ui/transition-helper.js";
import { Settings } from "./settings.js";
import {
  formatConfiguredDate,
  formatConfiguredTime,
  formatDayKey,
  getTimeDisplaySettings,
  localDateParts,
  localDayKey,
} from "../core/format.js";

export async function _renderUsageSectionImpl(this: any): Promise<void> {
    // Reentrancy guard: _renderUsageSection awaits `import("chart.js")`, so
    // overlapping triggers (refresh callback + tab switch + autorun on
    // usageStats change) are coalesced into a single re-run.
    if (this._usageRendering) {
      this._usageRenderPending = true;
      return;
    }
    this._usageRendering = true;
    try {
      const el = this.panels.usage;
      if (!el) return;
      const stats = getState().usageStats;
      const muted = getComputedStyle(document.documentElement).getPropertyValue("--text-muted").trim() || "#666";
      const locale = getLocale();
      const localeChanged = locale !== this._lastUsageLocaleRendered;

      // Nothing visibly changed (same data push, same theme tone, same
      // grouping, same locale) and the panel already carries its rendered
      // state — skip entirely so a mere panel switch never replays the
      // loading state.
      const renderedMarker = stats
        ? el.querySelector("#usage-metrics")
        : el.querySelector("#usage-empty");
      if (
        renderedMarker &&
        stats === this._lastUsageStatsRendered &&
        muted === this._lastUsageMutedRendered &&
        this._usageGroupBy === this._lastUsageGroupByRendered &&
        locale === this._lastUsageLocaleRendered
      ) {
        return;
      }

      // A locale switch rebuilds the whole section from scratch: translated
      // strings and locale-formatted dates (metric labels, heatmap month
      // captions, chart day labels) are baked into the DOM/SVG at shell
      // build time, so an in-place text patch would miss the heatmap and
      // the chart.  Wipe the panel once — the empty-state guard and
      // needsShell below then rebuild everything in the new language.
      if (localeChanged && (el.querySelector("#usage-empty") || el.querySelector("#usage-metrics") || el.querySelector("#usage-loading"))) {
        el.innerHTML = "";
      }

      if (!stats && isDataLoading("usage")) {
        if (!el.querySelector("#usage-loading")) {
          el.innerHTML = `
            <div class="settings-section-title">
              ${lucideIcon("chart-column", "lucide section-title-icon")}
              <span class="section-title-text">${t("settings.usageStats")}</span>
            </div>
            <div class="usage-empty" id="usage-loading">${spinnerHtml()}</div>`;
          if (typeof (window as any).lucide !== "undefined") {
            (window as any).lucide.createIcons({ root: el });
          }
        }
        this._lastUsageStatsRendered = stats;
        this._lastUsageMutedRendered = muted;
        this._lastUsageGroupByRendered = this._usageGroupBy;
        this._lastUsageLocaleRendered = locale;
        return;
      }

      if (!stats || stats.total_sessions === 0) {
        // No data — render the empty state (only when not already shown, so a
        // refresh that returns no data doesn't flicker the whole panel).
        if (!el.querySelector("#usage-empty")) {
          el.innerHTML = `
            <div class="settings-section-title">
              ${lucideIcon("chart-column", "lucide section-title-icon")}
              <span class="section-title-text">${t("settings.usageStats")}</span>
              <button class="btn-icon flex-spacer" id="btn-refresh-usage-empty" data-tooltip="${t("settings.refresh")}">
                ${lucideIcon("refresh-cw")}
              </button>
            </div>
            <div class="usage-empty" id="usage-empty">
              <div class="usage-empty-icon">${lucideIcon("chart-column")}</div>
              <div class="usage-empty-text">${t("settings.noUsageData")}</div>
            </div>`;
          document.getElementById("btn-refresh-usage-empty")?.addEventListener("click", () => {
            send({ type: "get_usage_stats" });
          });
          if (typeof (window as any).lucide !== "undefined") {
            (window as any).lucide.createIcons({ root: el });
          }
        }
        this._lastUsageStatsRendered = stats;
        this._lastUsageMutedRendered = muted;
        this._lastUsageGroupByRendered = this._usageGroupBy;
        this._lastUsageLocaleRendered = locale;
        return;
      }

      const groupBy = this._usageGroupBy;
      const model = this._computeUsageChartModel(stats.sessions || [], groupBy);

      // Build the static shell (title + icon + metrics container + activity
      // heatmap + chart box) only when it isn't already present.  A refresh /
      // autorun / re-entry that finds an existing shell skips this and only
      // updates the concrete data below — so the section title, its icon and
      // the activity heatmap never re-render on refresh.
      const needsShell = !el.querySelector("#usage-metrics");

      if (needsShell) {
        const heatmap = this._renderUsageHeatmap(stats.sessions || [], muted);
        const unifiedChart = this._renderUnifiedDailyBarChart(model, groupBy, muted);
        el.innerHTML = `
          <div class="settings-section-title">
            ${lucideIcon("chart-column", "lucide section-title-icon")}
            <span class="section-title-text">${t("settings.usageStats")}</span>
            <button class="btn-icon flex-spacer" id="btn-refresh-usage-chart" data-tooltip="${t("settings.refresh")}">
              ${lucideIcon("refresh-cw")}
            </button>
          </div>

          <div class="usage-metrics" id="usage-metrics">
            ${this._metricHtml("usage-metric-sessions", stats.total_sessions, "settings.totalSessions")}
            <div class="usage-metric-vr"></div>
            ${this._metricHtml("usage-metric-tokens", this._formatNumber(stats.total_tokens), "settings.totalTokens")}
            <div class="usage-metric-vr"></div>
            ${this._metricHtml("usage-metric-input", this._formatNumber(stats.total_input_tokens), "settings.totalInputTokens")}
            <div class="usage-metric-vr"></div>
            ${this._metricHtml("usage-metric-output", this._formatNumber(stats.total_output_tokens), "settings.totalOutputTokens")}
            <div class="usage-metric-vr"></div>
            ${this._metricHtml("usage-metric-cache", this._formatCacheRate(stats.cache_hit_rate), "settings.cacheHitRate")}
            <div class="usage-metric-vr"></div>
            ${this._metricHtml("usage-metric-tools", stats.total_tool_calls, "settings.totalToolCalls")}
          </div>

          ${heatmap}

          ${unifiedChart}`;

        document.getElementById("btn-refresh-usage-chart")?.addEventListener("click", () => {
          send({ type: "get_usage_stats" });
        });
        el.querySelectorAll(".usage-groupby-seg .seg-item").forEach((btn: Element) => {
          btn.addEventListener("click", () => {
            const mode = (btn as HTMLElement).getAttribute("data-groupby") as "model" | "channel";
            if (mode) this._applyUsageGrouping(mode);
          });
        });
        if (typeof (window as any).lucide !== "undefined") {
          (window as any).lucide.createIcons({ root: el });
        }
      }

      // ---- in-place DATA update (runs on every render / refresh) ----
      const metricsEl = el.querySelector("#usage-metrics") as HTMLElement | null;
      const chartWrap = el.querySelector("#usage-chart-wrap") as HTMLElement | null;
      const canvas = el.querySelector("#usage-bar-chart") as HTMLCanvasElement | null;

      // Show the loading ring overlay on the data regions while we recompute.
      metricsEl?.classList.add("is-loading");
      chartWrap?.classList.remove("is-ready");

      // Metric numbers update synchronously.
      this._setMetricValue(el, "usage-metric-sessions", String(stats.total_sessions));
      this._setMetricValue(el, "usage-metric-tokens", this._formatNumber(stats.total_tokens));
      this._setMetricValue(el, "usage-metric-input", this._formatNumber(stats.total_input_tokens));
      this._setMetricValue(el, "usage-metric-output", this._formatNumber(stats.total_output_tokens));
      this._setMetricValue(el, "usage-metric-cache", this._formatCacheRate(stats.cache_hit_rate));
      this._setMetricValue(el, "usage-metric-tools", String(stats.total_tool_calls));

      // Legend + segment highlight follow the grouping silently.  The section
      // title is a static "Daily usage" — the By model / By mode toggle already
      // states which grouping is active, so the title never changes.
      const legendEl = el.querySelector(".usage-legend") as HTMLElement | null;
      if (legendEl) legendEl.innerHTML = model.legendHtml;
      el.querySelectorAll(".usage-groupby-seg .seg-item").forEach((b: Element) => {
        const isActive = (b as HTMLElement).getAttribute("data-groupby") === groupBy;
        b.classList.toggle("active", isActive);
        (b as HTMLElement).setAttribute("aria-selected", String(isActive));
      });

      // Lazy-load Chart.js (cached after first resolve).
      const { Chart, registerables } = await import("chart.js");
      Chart.register(...registerables);

      if (needsShell) {
        // Fresh canvas — build a new instance.
        if (this._usageBarChart) {
          this._usageBarChart.destroy();
          this._usageBarChart = null;
        }
        if (canvas && this._usageBarChartData) {
          const data = this._usageBarChartData;
          this._usageBarChart = new Chart(canvas, {
            type: "bar",
            data: { labels: data.labels, datasets: data.datasets },
            options: {
              responsive: true,
              maintainAspectRatio: false,
              interaction: { mode: "index", intersect: false },
              // The loading ring overlay already conveys "loading"; disable the
              // chart's own entry animation so switching/refreshing doesn't
              // re-flicker the bars.
              animation: false,
              plugins: {
                legend: { display: false },
                // Native Chart.js tooltip disabled in favour of our global custom
                // tooltip (see tooltip.ts) which matches the app's design system.
                tooltip: { enabled: false },
              },
              onHover: (event: any, activeElements: any[]) => {
                const d = this._usageBarChartData;
                if (!d || !activeElements || activeElements.length === 0) {
                  hideTooltip();
                  return;
                }
                const idx = activeElements[0].index;
                const day = d.labels[idx];
                const lines = [`${day}`];
                let total = 0;
                for (const ds of d.datasets) {
                  const v = (ds.data as any[])[idx] || 0;
                  if (v > 0) {
                    lines.push(`${ds.label}: ${this._formatNumber(v)}`);
                    total += v;
                  }
                }
                lines.push(`${t("settings.chartTotal")}: ${this._formatNumber(total)}`);
                const rect = canvas!.getBoundingClientRect();
                const x = rect.left + (event?.x ?? rect.width / 2);
                const y = rect.top + (event?.y ?? 0);
                showTooltipAt(lines.join("\n"), x, y);
              },
              scales: {
                x: {
                  stacked: true,
                  grid: { color: "rgba(224,226,242,0.08)" },
                  ticks: { color: muted, font: { size: 10 } },
                },
                y: {
                  stacked: true,
                  beginAtZero: true,
                  grid: { color: "rgba(224,226,242,0.08)" },
                  ticks: {
                    color: muted,
                    font: { size: 10 },
                    callback: (v: any) => this._formatNumber(Number(v)),
                  },
                },
              },
            },
          });
          canvas.addEventListener("mouseleave", () => hideTooltip());
        }
      } else if (this._usageBarChart) {
        // Same canvas — update in place, no recreate, no flicker.
        this._usageBarChart.data.labels = this._usageBarChartData!.labels as any;
        this._usageBarChart.data.datasets = this._usageBarChartData!.datasets as any;
        this._usageBarChart.update();
      }

      // Reveal the data: drop the loading overlay.
      metricsEl?.classList.remove("is-loading");
      requestAnimationFrame(() => chartWrap?.classList.add("is-ready"));
      this._lastUsageStatsRendered = stats;
      this._lastUsageMutedRendered = muted;
      this._lastUsageGroupByRendered = this._usageGroupBy;
      this._lastUsageLocaleRendered = locale;
    } finally {
      this._usageRendering = false;
      if (this._usageRenderPending) {
        this._usageRenderPending = false;
        void this._renderUsageSection();
      }
    }
}

/** Build one metric cell (value + label) with a hidden spinner that is
 * revealed only while the metrics row is in its loading state. */
export function _metricHtmlImpl(this: any, id: string, value: string | number, labelKey: string): string {
    return `
          <div class="usage-metric">
            <span class="usage-metric-value" id="${id}">${value}</span>
            <span class="usage-metric-spinner">${spinnerHtml()}</span>
            <span class="usage-metric-label">${t(labelKey)}</span>
          </div>`;
}

/** Update a metric cell's numeric value in place (no DOM rebuild). */
export function _setMetricValueImpl(this: any, root: HTMLElement, id: string, value: string): void {
    const node = root.querySelector("#" + id) as HTMLElement | null;
    if (node) node.textContent = value;
}

/** Pure data computation for the unified daily bar chart.  Shared by the
 * full panel render and the lightweight in-place re-grouping so the
 * (somewhat heavy) aggregation is defined exactly once. */
export function _computeUsageChartModelImpl(
    this: any,
    sessions: UsageStatsSessionEntry[],
    groupBy: "model" | "channel",
  ): {
    days: string[];
    groupOrder: string[];
    cellMap: Record<string, Record<string, { tokens: number; count: number; turns: number; tools: number }>>;
    groupColor: Record<string, string>;
    groupTotals: Record<string, { tokens: number; status?: string }>;
    truncated: boolean;
    labels: string[];
    datasets: any[];
    legendHtml: string;
  } {
    // Collect every day that has any session, sorted ascending.
    const daySet = new Set<string>();
    for (const s of sessions) {
      const ts = s.last_active || s.first_active;
      const dk = this._formatDayKey(ts);
      if (dk) daySet.add(dk);
    }
    const allDays = Array.from(daySet).sort();
    // Cap the bar chart to the most recent 60 days so bars stay readable
    // with many models.  Older days are still counted in metrics and
    // shown in the heatmap; we just don't draw them in the daily chart.
    const BAR_CHART_DAY_LIMIT = 60;
    const days = allDays.slice(-BAR_CHART_DAY_LIMIT);

    // Collect every group (model or channel) that appears, sort by total tokens descending.
    // Demo mode masks model group names (legend, chart tooltips, dataset labels
    // all render from the masked key); channel names are built-in mode labels.
    const groupKeyOf = (s: UsageStatsSessionEntry): string => {
      if (groupBy === "model") {
        const raw = s.model || "(unknown model)";
        return isDemoMode() ? demoModelName(raw) : raw;
      }
      return this._channelDisplayName(s.channel || "normal");
    };
    const groupTotals: Record<string, { tokens: number; status?: string }> = {};
    for (const s of sessions) {
      const g = groupKeyOf(s);
      if (!groupTotals[g]) groupTotals[g] = { tokens: 0, status: s.model_status };
      groupTotals[g].tokens += s.total_tokens || 0;
    }
    const groupOrder = Object.keys(groupTotals).sort(
      (a, b) => (groupTotals[b].tokens - groupTotals[a].tokens) || a.localeCompare(b)
    );
    const groupColor: Record<string, string> = {};
    groupOrder.forEach((g, i) => {
      groupColor[g] = Settings.CHART_COLORS[i % Settings.CHART_COLORS.length];
    });

    // Build (day, group) → { tokens, count, turns, tools } matrix.
    const cellMap: Record<string, Record<string, { tokens: number; count: number; turns: number; tools: number }>> = {};
    for (const s of sessions) {
      const ts = s.last_active || s.first_active;
      const dk = this._formatDayKey(ts);
      if (!dk) continue;
      const g = groupKeyOf(s);
      if (!cellMap[dk]) cellMap[dk] = {};
      if (!cellMap[dk][g]) cellMap[dk][g] = { tokens: 0, count: 0, turns: 0, tools: 0 };
      const cell = cellMap[dk][g];
      cell.tokens += s.total_tokens || 0;
      cell.count += 1;
      cell.turns += s.turns || 0;
      cell.tools += s.tool_calls || 0;
    }

    const truncated = allDays.length > days.length;
    const labels = days.map((d) => this._shortDay(d));
    const datasets = groupOrder.map((g) => ({
      label: g,
      data: days.map((d) => cellMap[d]?.[g]?.tokens || 0),
      backgroundColor: groupColor[g],
      borderColor: groupColor[g],
      borderWidth: 0,
      borderRadius: 2,
      maxBarThickness: 28,
      stack: "usage",
    }));
    this._usageBarChartData = { labels, datasets };

    // Legend: top groups by tokens, one compact `dot + name` item each.
    // Usage and deleted/unknown status live in the hover tooltip
    // (`data-tooltip`, newlines honoured by the global tooltip) instead of
    // inline tags after the name.  The global tooltip handler is delegated,
    // so dynamically inserted items need no re-init.
    const LEGEND_MAX = 8;
    const legendEntries = groupOrder.filter((g) => (groupTotals[g]?.tokens || 0) > 0);
    const legendHtml =
      legendEntries
        .slice(0, LEGEND_MAX)
        .map((g) => {
          const color = groupColor[g];
          const total = groupTotals[g]?.tokens || 0;
          const status = groupTotals[g]?.status;
          const tipLines = [g, `${t("settings.usageTipTokens")}: ${this._formatNumber(total)}`];
          if (groupBy === "model" && status === "deleted") tipLines.push(t("settings.deletedModel"));
          else if (groupBy === "model" && status === "unknown") tipLines.push(t("settings.unknownModel"));
          return `
          <div class="usage-legend-item" data-tooltip="${this.esc(tipLines.join("\n"))}">
            <span class="usage-model-dot" style="background:${color}"></span>
            <span class="usage-legend-name">${this.esc(g)}</span>
          </div>`;
        })
        .join("") +
      (legendEntries.length > LEGEND_MAX
        ? `<div class="usage-legend-item usage-legend-item--more" data-tooltip="${this.esc(legendEntries.slice(LEGEND_MAX).join("\n"))}">+${legendEntries.length - LEGEND_MAX}</div>`
        : "");

    return { days, groupOrder, cellMap, groupColor, groupTotals, truncated, labels, datasets, legendHtml };
}

/** Switch the daily chart grouping (by model / by channel) without rebuilding
 * the whole panel.  Reuses the existing Chart.js instance and swaps only the
 * datasets + legend, then fades the new state back in. */
export function _applyUsageGroupingImpl(this: any, mode: "model" | "channel"): void {
    if (mode === this._usageGroupBy) return;
    const el = this.panels.usage;
    if (!el) return;
    const stats = getState().usageStats;
    if (!stats || stats.total_sessions === 0) return;

    this._usageGroupBy = mode;
    // Update the segment highlight immediately for responsiveness.
    el.querySelectorAll(".usage-groupby-seg .seg-item").forEach((b: Element) => {
      const isActive = (b as HTMLElement).getAttribute("data-groupby") === mode;
      b.classList.toggle("active", isActive);
      (b as HTMLElement).setAttribute("aria-selected", String(isActive));
    });

    // If a full render is currently in flight, let it finish and coalesce.
    if (this._usageRendering) {
      this._usageRenderPending = true;
      return;
    }
    this._usageRendering = true;
    try {
      const wrap = el.querySelector("#usage-chart-wrap") as HTMLElement | null;
      const chartBox = el.querySelector(".usage-chart-box") as HTMLElement | null;
      const legendEl = el.querySelector(".usage-legend") as HTMLElement | null;

      // Cross-fade (by-model ⇄ by-channel) instead of a loading flicker: fade
      // the chart, its title and the legend out (the loading ring stays hidden
      // because .is-ready is never removed), swap the data while invisible,
      // then fade the new state back in — a dissolve like the app's
      // mode-switch motion.
      const fade = TransitionHelper.step("--duration-fast", 120);
      wrap?.classList.add("is-switching");
      chartBox?.classList.add("is-switching");

      window.setTimeout(() => {
        const liveMode = this._usageGroupBy;
        const model = this._computeUsageChartModel(stats.sessions || [], liveMode);
        if (this._usageBarChart) {
          this._usageBarChart.data.labels = model.labels as any;
          this._usageBarChart.data.datasets = model.datasets as any;
          this._usageBarChart.update();
        }
        if (legendEl) legendEl.innerHTML = model.legendHtml;
        wrap?.classList.remove("is-switching");
        chartBox?.classList.remove("is-switching");
        // The DOM now reflects this grouping — keep the render-dedup marker
        // in sync so a later panel re-entry with unchanged data can skip.
        this._lastUsageGroupByRendered = liveMode;
      }, fade);
    } finally {
      this._usageRendering = false;
      if (this._usageRenderPending) {
        this._usageRenderPending = false;
        void this._renderUsageSection();
      }
    }
}

/** Map channel identifier to a display label.
 * Adapter names are never hardcoded renderer-side: the connector plugin's
 * declarative `ui` spec (gateway status payload) is the single source of
 * truth, so uninstalling a plugin removes its label instead of leaving a
 * stale entry behind.  Only execution-mode labels (not adapters) stay
 * local, and unknown channels fall back to their raw id.
 *
 * The two desktop kinds speak the app's canonical mode names -- `mode.normal`
 * (通用 / General) and `mode.workspace` (工作 / Work).  No surface may show a
 * raw wire value or a merged "general work" label: a conversation is either
 * general or work. */
export function _channelDisplayNameImpl(this: any, channel: string): string {
    const modes: Record<string, string> = {
      normal: t("mode.normal"),
      workspace: t("mode.workspace"),
      sub_agent: t("settings.modeAutomation"),
    };
    // Normalise to lowercase so "QQBot" and "qqbot" resolve to the same label.
    const id = channel.toLowerCase();
    const modeLabel = modes[id];
    if (modeLabel) return modeLabel;
    const ui = (getState().gatewayStatus?.adapters ?? [])
      .find(a => a.name.toLowerCase() === id)?.ui as { name?: string } | undefined;
    return ui?.name || channel;
}

/** YYYY-MM-DD key for grouping sessions by calendar day (local time). */
export function _formatDayKeyImpl(this: any, timestamp: number): string {
    if (!timestamp || timestamp <= 0) return "";
    return localDayKey(timestamp * 1000);
}

/**
 * Render one unified bar chart covering all models.  X axis = days,
 * Y axis = tokens per day.  Each day's bar is a single stacked column
 * where every model contributes one colored segment (fixed color from
 * :data:`Settings.CHART_COLORS`).  Stacked layout means all models
 * share the same bar per day, distinguished only by color.  A legend
 * below the chart maps every model name to its color and shows a
 * "(deleted)" / "(unknown)" tag for models that are no longer configured.
 */
export function _renderUnifiedDailyBarChartImpl(
    this: any,
    model: {
      days: string[];
      groupOrder: string[];
      truncated: boolean;
      legendHtml: string;
    },
    groupBy: "model" | "channel" = "model",
    muted: string = "",
  ): string {
    if (model.days.length === 0 || model.groupOrder.length === 0) return "";

    return `
      <div class="settings-section-title">
        ${lucideIcon("bar-chart-3", "lucide section-title-icon")}
        <span class="section-title-text">${t("settings.dailyUsage")}</span>
        <div class="seg usage-groupby-seg">
          <button class="seg-item${groupBy === "model" ? " active" : ""}" data-groupby="model" aria-selected="${groupBy === "model" ? "true" : "false"}">${t("settings.usageGroupByModel")}</button>
          <button class="seg-item${groupBy === "channel" ? " active" : ""}" data-groupby="channel" aria-selected="${groupBy === "channel" ? "true" : "false"}">${t("settings.usageGroupByMode")}</button>
        </div>
      </div>
      <div class="usage-chart-box">
        <div class="usage-heatmap-stats">
          ${model.truncated ? `<div class="usage-heatmap-stat"><span>${t("settings.olderDaysHidden")}</span></div>` : ""}
        </div>
        <div class="usage-chart-canvas-wrap" id="usage-chart-wrap">
          <canvas id="usage-bar-chart"></canvas>
          <div class="usage-chart-loading" aria-hidden="true">${spinnerHtml()}</div>
        </div>
        <div class="usage-legend">${model.legendHtml}</div>
      </div>`;
}

/** "2026-06-22" -> "Jun 22" for compact X-axis labels. */
export function _shortDayImpl(this: any, iso: string): string {
    if (!iso) return "";
    return formatDayKey(iso);
}

/**
 * Render a daily activity heatmap.  Each day is one column with 6
 * rows, one per 4-hour block of the day (00:00 at the top, 20:00 at
 * the bottom) × N day columns (one per calendar day, newest on the
 * right).  Cell color encodes total tokens consumed during that
 * 4-hour block of that day, summed across every model.
 *
 * Color scale: empty = light/neutral, more activity = deeper brand
 * green.  Empty reads as "less = white, more = green": an empty cell is not a
 * dark block but the panel background with a thin border, so the chart reads
 * as mostly white with green dots marking activity.
 *
 * Layout is intentionally compact: small cells, small fonts, and
 * the SVG total width grows with the day count so the container
 * scrolls horizontally for long histories.
 */
export function _renderUsageHeatmapImpl(this: any, sessions: UsageStatsSessionEntry[], muted: string): string {
    if (!sessions || sessions.length === 0) return "";
    const loc = getIntlLocale();

    // Aggregate sessions by (day, 4-hour block).  Each day is one column
    // with BLOCKS rows; every row spans 4 hours of the day so the chart
    // stays compact (6 rows instead of 24 tiny hourly boxes).
    const BLOCK_HOURS = 4;
    const BLOCKS = Math.floor(24 / BLOCK_HOURS); // 6 rows
    const cellTokens: Record<string, number> = {};
    for (const s of sessions) {
      const ts = s.last_active || s.first_active;
      if (!ts) continue;
      const dayKey = this._formatDayKey(ts);
      if (!dayKey) continue;
      const block = Math.floor(localDateParts(ts * 1000).hour / BLOCK_HOURS);
      cellTokens[`${dayKey}|${block}`] = (cellTokens[`${dayKey}|${block}`] || 0) + (s.total_tokens || 0);
    }

    // Determine the date range.  Always show at least MIN_DAYS of
    // calendar so a user with one session doesn't see a single bar.
    const MIN_DAYS = 30;    // minimum visible days (~1 month)
    const MAX_DAYS = 60;    // cap at the recent ~2 months so it stays readable
    const activeTs = sessions.map(s => (s.last_active || s.first_active) * 1000).filter(t => t);
    const latestMs = Math.max(...activeTs);
    const earliestMs = Math.min(...activeTs);
    const utcDay = (ms: number): Date => {
      const p = localDateParts(ms);
      return new Date(Date.UTC(p.year, p.month - 1, p.day));
    };
    const earliestDate = utcDay(earliestMs);
    const endDate = utcDay(latestMs);
    let startDate = new Date(earliestDate);
    const totalDays = Math.round((endDate.getTime() - startDate.getTime()) / 86400000) + 1;
    let numDays = totalDays;
    if (numDays < MIN_DAYS) {
      // Pad backwards so we always show at least MIN_DAYS columns.
      const newStart = new Date(endDate);
      newStart.setUTCDate(newStart.getUTCDate() - (MIN_DAYS - 1));
      startDate = newStart;
      numDays = MIN_DAYS;
    } else if (numDays > MAX_DAYS) {
      // Crop to the most recent MAX_DAYS so the chart stays readable.
      const newStart = new Date(endDate);
      newStart.setUTCDate(newStart.getUTCDate() - (MAX_DAYS - 1));
      startDate = newStart;
      numDays = MAX_DAYS;
    }

    // Max value for color scaling.
    let maxCell = 0;
    for (const k of Object.keys(cellTokens)) {
      if (cellTokens[k] > maxCell) maxCell = cellTokens[k];
    }
    if (maxCell <= 0) {
      // No usage at all -- still render the grid so the user sees the shape.
      maxCell = 1;
    }

    // Layout -- square cells that fill the panel width.  With only
    // BLOCKS (6) rows the chart stays short; each cell spans 4 hours.
    // The chart is capped at the recent 3 months (this month + the
    // previous two) and scales to fit the panel (no horizontal scroll),
    // so the cells spread out to fill the available width.
    // Square cells with a UNIFORM gap in all four directions
    // (left/right/top/bottom).  Every gap equals cellGap so the grid reads as
    // a clean checkerboard rather than stretching the day columns to fill the
    // panel width.  The scroll container has overflow-x:auto for long
    // histories.
    const cellW = 12, cellH = 12, cellGap = 4;
    const cellRadius = 2;
    const PL = 6, PR = 6, PT = 14, PB = 20;
    const stride = cellW + cellGap; // uniform horizontal gap == cellGap
    const W = PL + numDays * stride - cellGap + PR;
    const H = PT + BLOCKS * (cellH + cellGap) - cellGap + PB;

    // Today marker -- highlight the column for today.
    const todayKey = this._formatDayKey(Math.floor(Date.now() / 1000));

    // Color ramp: 5 stops.  Empty cell reads as "no colour" (the panel
    // surface), and activity ramps up as a tint of the theme accent, so the
    // chart visually inverts to "less = surface, more = accent".
    //
    // Everything comes from tokens, so the ramp follows the active skin:
    // `--accent` is the brand hue and `--usage-hm-base` / `--usage-hm-empty`
    // are the per-mode heatmap surfaces declared in styles.css.
    const baseBg = "var(--usage-hm-base, #ffffff)";
    const emptyColor = "var(--usage-hm-empty, #f3f4f6)";
    const ramp = [
      emptyColor,
      `color-mix(in srgb, var(--accent) 22%, ${baseBg})`,
      `color-mix(in srgb, var(--accent) 45%, ${baseBg})`,
      `color-mix(in srgb, var(--accent) 70%, ${baseBg})`,
      `color-mix(in srgb, var(--accent) 92%, ${baseBg})`,
    ];
    const pickColor = (v: number): string => {
      if (v <= 0) return ramp[0];
      const t = v / maxCell;
      let idx = 1;
      if (t > 0.75) idx = 4;
      else if (t > 0.5) idx = 3;
      else if (t > 0.25) idx = 2;
      return ramp[idx];
    };

    // No left-axis hour labels; cells start at the panel edge.

    // Day labels along the bottom: only month names (e.g. "Jul"), shown once
    // at the first column of each month.  No day numbers, no weekly ticks —
    // month-only axis labels.  The first label is left-anchored and the last
    // is right-anchored so the text never spills outside the SVG viewBox
    // (which would clip it); a single month is centered.
    // Labels live in the bottom padding band between the last cell row
    // (cellsBottom) and the SVG bottom edge (H).  Center them vertically in
    // that band via dominant-baseline so they never clip at the viewBox
    // bottom.
    const cellsBottom = PT + BLOCKS * (cellH + cellGap) - cellGap;
    const labelY = (cellsBottom + H) / 2;
    const labelInfos: { x: number; label: string }[] = [];
    let lastMonth = -1;
    for (let d = 0; d < numDays; d++) {
      const colDate = new Date(startDate);
      colDate.setUTCDate(colDate.getUTCDate() + d);
      const m = colDate.getUTCMonth();
      if (m !== lastMonth) {
        lastMonth = m;
        const x = PL + d * stride + cellW / 2;
        const label = colDate.toLocaleDateString(loc, { month: "short", timeZone: "UTC" });
        labelInfos.push({ x, label });
      }
    }
    const dayLabels = labelInfos.map((info, i) => {
      let anchor: string;
      let tx: number;
      if (labelInfos.length === 1) {
        anchor = "middle";
        tx = W / 2;
      } else if (i === 0) {
        anchor = "start";
        tx = info.x;
      } else if (i === labelInfos.length - 1) {
        anchor = "end";
        tx = info.x;
      } else {
        anchor = "middle";
        tx = info.x;
      }
      return `<text x="${tx.toFixed(1)}" y="${labelY.toFixed(1)}" ` +
        `text-anchor="${anchor}" dominant-baseline="central" ` +
        `fill="var(--text-secondary)" ` +
        `style="font-size:10px;font-weight:500;font-family:var(--font-sans);">` +
        `${info.label}</text>`;
    });

    // Cells: one per (day, 4-hour block).  Only render cells inside the
    // data range; padding cells stay empty (drawn with the empty color).
    // The native SVG <title> is replaced by data-tooltip so our global
    // custom tooltip (tooltip.ts) renders the hover hint instead.
    const cells: string[] = [];
    const clockFormat = getTimeDisplaySettings().timeFormat;
    const formatHour = (hour: number): string => {
      if (clockFormat === "12h") {
        return `${hour % 12 || 12}:00 ${hour < 12 ? "AM" : "PM"}`;
      }
      return `${String(hour).padStart(2, "0")}:00`;
    };
    for (let d = 0; d < numDays; d++) {
      const colDate = new Date(startDate);
      colDate.setUTCDate(colDate.getUTCDate() + d);
      const dayKey = `${colDate.getUTCFullYear()}-${String(colDate.getUTCMonth() + 1).padStart(2, "0")}-${String(colDate.getUTCDate()).padStart(2, "0")}`;
      const isToday = dayKey === todayKey;
      const dayLabel = formatDayKey(dayKey);
      for (let b = 0; b < BLOCKS; b++) {
        const v = cellTokens[`${dayKey}|${b}`] || 0;
        const x = PL + d * stride;
        const y = PT + b * (cellH + cellGap);
        const fill = pickColor(v);
        const startH = b * BLOCK_HOURS;
        const endH = startH + BLOCK_HOURS;
        const rangeLabel = `${formatHour(startH)}–${formatHour(endH)}`;
        const tooltip = v > 0
          ? `${dayLabel} ${rangeLabel}\n${this._formatNumber(v)} tokens`
          : `${dayLabel} ${rangeLabel}\n${t("settings.usageNoActivity")}`;
        // Empty cells get a hairline border so the grid is visible
        // even on a fully-empty day.  Today's column gets a slightly
        // thicker green ring on the topmost block (b=0) to anchor the
        // eye.
        const stroke = isToday && b === 0
          ? "var(--accent)"
          : "var(--usage-hm-border, rgba(15, 23, 42, 0.08))";
        const strokeW = isToday && b === 0 ? 1 : 0.75;
        cells.push(
          `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${cellW}" height="${cellH}" ` +
          `rx="${cellRadius}" ry="${cellRadius}" fill="${fill}" ` +
          `stroke="${stroke}" stroke-width="${strokeW}" class="usage-hm-cell" ` +
          `data-day="${this.esc(dayKey)}" data-block="${b}" ` +
          `data-tooltip="${this.esc(tooltip)}"></rect>`
        );
      }
    }

    // Legend row at the bottom -- "Less" ... ramp swatches ... "More".
    const legendCellSize = 12;
    const legendGap = 3;
    const legendW = ramp.length * legendCellSize + (ramp.length - 1) * legendGap;
    const legendRects = ramp.map((c, i) =>
      `<rect x="${i * (legendCellSize + legendGap)}" y="0" width="${legendCellSize}" height="${legendCellSize}" rx="0" ry="0" ` +
      `fill="${c}" stroke="var(--usage-hm-border, rgba(15, 23, 42, 0.08))" stroke-width="0.75"/>`
    ).join("");

    // Aggregate stats for the caption row.
    const daySet = new Set<string>();
    for (const s of sessions) {
      const ts = s.last_active || s.first_active;
      if (!ts) continue;
      const k = this._formatDayKey(ts);
      if (k) daySet.add(k);
    }
    const activeDays = daySet.size;
    const captionParts = [
      `<span class="usage-heatmap-num">${activeDays}</span> <span>${t("settings.activeDays") || "active days"}</span>`,
      `<span class="usage-heatmap-num">${numDays}</span> <span>${t("settings.days") || "days"}</span>`,
      `<span class="usage-heatmap-num">24</span> <span>${t("settings.hoursPerDay") || "hours"}</span>`,
    ];
    const captionHtml = captionParts
      .map(p => `<div class="usage-heatmap-stat">${p}</div>`)
      .join('<div class="usage-heatmap-stat-divider"></div>');

    return `
      <div class="settings-section-title">
        ${lucideIcon("calendar-days", "lucide section-title-icon")}
        <span class="section-title-text">${t("settings.activityHeatmap") || "Activity heatmap"}</span>
      </div>
      <div class="usage-chart-box usage-chart-box--compact">
        <div class="usage-heatmap-stats usage-heatmap-stats--compact">${captionHtml}</div>
        <div class="usage-heatmap-scroll">
          <svg viewBox="0 0 ${W} ${H}" xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="xMinYMid meet" style="width:100%;height:auto;display:block">
            ${cells.join("")}
            ${dayLabels.join("")}
          </svg>
        </div>
        <div class="usage-heatmap-legend usage-heatmap-legend--compact">
          <span class="usage-heatmap-legend-label">${t("settings.less") || "Less"}</span>
          <svg width="${legendW}" height="${legendCellSize}" viewBox="0 0 ${legendW} ${legendCellSize}" xmlns="http://www.w3.org/2000/svg">${legendRects}</svg>
          <span class="usage-heatmap-legend-label">${t("settings.more") || "More"}</span>
        </div>
      </div>`;
}

/** Render the unified daily token-usage chart as a self-contained `<svg>`
 * stacked bar chart (one bar per day, one segment per model).
 * @param sessions Session entries to aggregate by day and model.
 * @param accent   Color used for the most recent / emphasized series.
 * @param muted    Color used for de-emphasized series and axes.
 * @returns Inline SVG markup string. */
export function _renderSvgLineChartImpl(this: any, sessions: UsageStatsSessionEntry[], accent: string, muted: string): string {
    const W = 600, H = 200;
    const PT = 16, PR = 16, PB = 32, PL = 48;
    const cw = W - PL - PR, ch = H - PT - PB;
    const values = sessions.map(s => s.total_tokens);
    const maxVal = Math.max(...values, 1);
    const n = sessions.length;

    const points = values.map((v, i) => ({
      x: PL + (n > 1 ? (i / (n - 1)) * cw : cw / 2),
      y: PT + ch - (v / maxVal) * ch,
      v,
      s: sessions[i],
    }));

    // Y axis grid
    const gridY: { y: number; label: string }[] = [];
    for (let i = 0; i <= 4; i++) {
      const y = PT + (i / 4) * ch;
      gridY.push({ y, label: this._formatNumber(Math.round(maxVal * (1 - i / 4))) });
    }

    // X axis labels
    const xLabels: { x: number; label: string }[] = [];
    const labelCount = Math.min(n, 6);
    const step = Math.max(1, Math.floor((n - 1) / (labelCount - 1)));
    for (let i = 0; i < n; i += step) {
      xLabels.push({ x: points[i].x, label: this._formatSessionDate(sessions[i].first_active) });
    }
    if (xLabels.length === 0 || xLabels[xLabels.length - 1].x !== points[n - 1].x) {
      xLabels.push({ x: points[n - 1].x, label: this._formatSessionDate(sessions[n - 1].first_active) });
    }

    const polyPts = points.map(p => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
    const areaPath = n > 0
      ? `M${points[0].x.toFixed(1)},${PT + ch} L${polyPts} L${points[n - 1].x.toFixed(1)},${PT + ch} Z`
      : "";
    const gradId = "lg-" + Math.random().toString(36).slice(2, 8);

    return `<svg viewBox="0 0 ${W} ${H}" xmlns="http://www.w3.org/2000/svg" style="width:100%;height:auto;display:block">
      <defs>
        <linearGradient id="${gradId}" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="${accent}" stop-opacity="0.25"/>
          <stop offset="100%" stop-color="${accent}" stop-opacity="0.02"/>
        </linearGradient>
      </defs>
      ${gridY.map(g => `
        <line x1="${PL}" y1="${g.y}" x2="${W - PR}" y2="${g.y}" stroke="var(--border-light)" stroke-width="1"/>
        <text x="${PL - 6}" y="${g.y + 4}" text-anchor="end" fill="${muted}" font-size="10">${g.label}</text>`).join("")}
      <path d="${areaPath}" fill="url(#${gradId})"/>
      <polyline points="${polyPts}" fill="none" stroke="${accent}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
      ${points.map(p => {
        const dateStr = this._formatSessionDate(p.s.first_active);
        const modelName = p.s.model && p.s.model !== "unknown" ? p.s.model : "";
        const tooltipLines = [
          dateStr ? `${t("settings.usageTipDate")}: ${dateStr}` : "",
          `${t("settings.usageTipTokens")}: ${p.v.toLocaleString()}`,
          modelName ? `${t("settings.usageTipModel")}: ${modelName}` : "",
          `${t("settings.usageTipTurns")}: ${p.s.turns}`,
          `${t("settings.usageTipToolCalls")}: ${p.s.tool_calls}`,
        ].filter(Boolean).join("  |  ");
        return `<g style="cursor:pointer">
          <circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="10" fill="transparent" stroke="transparent" stroke-width="10">
            <title>${this.esc(tooltipLines)}</title>
          </circle>
          <circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="3" fill="${accent}" stroke="var(--bg-primary)" stroke-width="1.5" pointer-events="none"/>
        </g>`;
      }).join("")}
      ${xLabels.map(xl => `<text x="${xl.x}" y="${H - 4}" text-anchor="middle" fill="${muted}" font-size="9">${this.esc(xl.label)}</text>`).join("")}
    </svg>`;
}

/** Render a token-share donut chart as a self-contained `<svg>` element.
 * @param entries Token totals keyed by series name.
 * @param accent  Color for the leading slice and the center label.
 * @returns Inline SVG markup string. */
export function _renderSvgDonutChartImpl(this: any, entries: [string, { total_tokens: number }][], accent: string): string {
    const total = entries.reduce((s, [, v]) => s + v.total_tokens, 0);
    const sorted = [...entries].sort((a, b) => b[1].total_tokens - a[1].total_tokens);
    const CX = 100, CY = 100, R = 68, SW = 26;
    const circ = 2 * Math.PI * R;

    let segments = "";
    let offset = 0;
    sorted.forEach(([name, data], i) => {
      const pct = data.total_tokens / total;
      const len = Math.max(circ * pct, 0.5);
      const color = Settings.CHART_COLORS[i % Settings.CHART_COLORS.length];
      const pctDisplay = (pct * 100).toFixed(1);
      const displayName = name === "unknown" ? "Unknown" : name;
      segments += `<g style="cursor:pointer">
        <circle cx="${CX}" cy="${CY}" r="${R}" fill="none" stroke="transparent" stroke-width="${SW + 8}" style="cursor:pointer">
          <title>${this.esc(displayName)}: ${this._formatNumber(data.total_tokens)} tokens (${pctDisplay}%)</title>
        </circle>
        <circle cx="${CX}" cy="${CY}" r="${R}" fill="none" stroke="${color}" stroke-width="${SW}"
        stroke-dasharray="${len.toFixed(1)} ${(circ - len).toFixed(1)}"
        stroke-dashoffset="${(-offset).toFixed(1)}"
        transform="rotate(-90, ${CX}, ${CY})" stroke-linecap="butt" pointer-events="none"/>
      </g>`;
      offset += len;
    });

    // Legend
    const maxLegend = 8;
    const legendItems = sorted.slice(0, maxLegend);
    const legend = legendItems.map(([name, data], i) => {
      const pct = ((data.total_tokens / total) * 100).toFixed(1);
      const displayName = name === "unknown" ? "Unknown" : name;
      return `<div class="donut-legend-item">
        <span class="donut-legend-dot" style="background:${Settings.CHART_COLORS[i % Settings.CHART_COLORS.length]}"></span>
        <span class="donut-legend-label">${this.esc(displayName)}</span>
        <span class="donut-legend-value">${pct}%</span>
      </div>`;
    }).join("");
    const more = sorted.length > maxLegend ? `<div class="donut-legend-item"><span class="donut-legend-label" style="color:var(--text-muted)">+${sorted.length - maxLegend} more</span></div>` : "";

    return `<div class="donut-wrap">
      <div class="donut-svg">
        <svg viewBox="0 0 200 200" xmlns="http://www.w3.org/2000/svg" style="width:100%;height:auto;max-width:180px">
          ${segments}
          <text x="${CX}" y="${CY - 6}" text-anchor="middle" fill="var(--text-primary)" font-size="18" font-weight="700">${this._formatNumber(total)}</text>
          <text x="${CX}" y="${CY + 12}" text-anchor="middle" fill="${accent}" font-size="10">tokens</text>
        </svg>
      </div>
      <div class="donut-legend">${legend}${more}</div>
    </div>`;
}

/** Render a ranked horizontal bar list (top 10 entries by value) as a
 * self-contained `<svg>` element.
 * @param entries   Values keyed by series name.
 * @param secondary Color used for the bars.
 * @returns Inline SVG markup string. */
export function _renderSvgToolBarImpl(this: any, entries: [string, number][], secondary: string): string {
    const sorted = [...entries].sort((a, b) => b[1] - a[1]).slice(0, 10);
    if (sorted.length === 0) return emptyState("wrench", t("settings.noToolData"));
    const maxVal = sorted[0][1] || 1;
    const BH = 26, H = sorted.length * BH + 8, W = 400, PL = 100, PR = 50, PT = 4;
    const bw = W - PL - PR;

    const bars = sorted.map(([name, count], i) => {
      const y = PT + i * BH;
      const w = (count / maxVal) * bw;
      const color = Settings.CHART_COLORS[(i + 3) % Settings.CHART_COLORS.length];
      return `
        <text x="${PL - 8}" y="${y + 16}" text-anchor="end" fill="var(--text-secondary)" font-size="11">${this.esc(name.length > 16 ? name.slice(0, 16) + "..." : name)}</text>
        <rect x="${PL}" y="${y + 3}" width="${Math.max(w, 4)}" height="18" rx="4" fill="${color}" opacity="0.85"/>
        <text x="${PL + Math.max(w, 4) + 5}" y="${y + 16}" fill="var(--text-primary)" font-size="11" font-weight="600">${count}</text>`;
    }).join("");

    return `<svg viewBox="0 0 ${W} ${H}" xmlns="http://www.w3.org/2000/svg" style="width:100%;height:auto;display:block">${bars}</svg>`;
}

/** Format a session timestamp as a short locale date label.
 * @param timestamp Epoch milliseconds; non-positive values yield "".
 * @returns Locale-formatted date string, or "" when absent. */
export function _formatSessionDateImpl(this: any, timestamp: number): string {
    if (!timestamp || timestamp <= 0) return "";
    if (Date.now() - timestamp * 1000 < 86400000) {
      return formatConfiguredTime(timestamp * 1000);
    }
    return formatConfiguredDate(timestamp * 1000);
}

/** Format a count into a compact human-readable string (e.g. "1.2M", "3.4k").
 * @param n Non-negative count to format.
 * @returns Compact formatted number string. */
export function _formatNumberImpl(this: any, n: number): string {
    if (n >= 1_000_000) return (n / 1_000_000).toFixed(1) + "M";
    if (n >= 1_000) return (n / 1_000).toFixed(1) + "K";
    return n.toLocaleString();
}

/** Format a prompt-cache hit rate (0–1) into a percentage string
 *  (e.g. "87.3%"). A rate of 0 renders as "0%".
 * @param rate Cache-hit ratio as reported by the usage aggregate.
 * @returns Percentage string. */
export function _formatCacheRateImpl(this: any, rate: number | undefined): string {
    if (!rate || rate <= 0) return "0%";
    return (rate * 100).toFixed(1) + "%";
}
