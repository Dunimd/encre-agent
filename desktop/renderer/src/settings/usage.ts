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
import type { PromptCacheReportEvent, UsageStatsDailyEntry, UsageStatsData, UsageStatsSessionEntry } from "../core/types.js";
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
  localDayKey,
} from "../core/format.js";

/**
 * Draws every day's usage as a single contiguous bar: all segments share one
 * snapped rectangle and one cumulative boundary, differing only in fill
 * colour.  Native Chart.js stacked datasets paint separate rectangles at
 * fractional pixel offsets, which leaves hairline seams / shifted edges
 * between colours; painting the whole stack ourselves removes that.
 */
const USAGE_STACKED_BARS_PLUGIN = {
    id: "usageStackedBars",
    afterDatasetsDraw(chart: any) {
      const ctx = chart.ctx;
      const chartArea = chart.chartArea;
      const yScale = chart.scales?.y;
      const datasets = chart.data?.datasets || [];
      const labels = chart.data?.labels || [];
      if (!ctx || !chartArea || !yScale) return;
      const dpr = Math.max(1, window.devicePixelRatio || 1);
      const snap = (v: number): number => Math.round(v * dpr) / dpr;
      ctx.save();
      ctx.beginPath();
      ctx.rect(chartArea.left, chartArea.top, chartArea.right - chartArea.left, chartArea.bottom - chartArea.top);
      ctx.clip();
      for (let di = 0; di < labels.length; di++) {
        let left = 0;
        let width = 0;
        for (let si = 0; si < datasets.length; si++) {
          const el = chart.getDatasetMeta(si)?.data?.[di];
          if (el && Number.isFinite(el.x) && Number.isFinite(el.width) && el.width > 0) {
            left = el.x - el.width / 2;
            width = el.width;
            break;
          }
        }
        if (width <= 0) continue;
        const xL = snap(left);
        const barW = snap(left + width) - xL;
        if (barW <= 0) continue;
        let acc = 0;
        for (let si = 0; si < datasets.length; si++) {
          const ds = datasets[si];
          const v = Number(ds.data?.[di]) || 0;
          if (v <= 0) continue;
          const y0 = snap(yScale.getPixelForValue(acc));
          const y1 = snap(yScale.getPixelForValue(acc + v));
          acc += v;
          if (y0 <= y1) continue;
          ctx.fillStyle = ds.usageColor || ds.backgroundColor;
          ctx.fillRect(xL, y1, barW, y0 - y1);
        }
      }
      ctx.restore();
    },
};

/** Real per-turn daily buckets from the backend; older backends without
 *  `daily_usage` fall back to the session summaries so the chart still renders. */
function usageDailyEntries(stats: UsageStatsData): UsageStatsDailyEntry[] {
    if (Array.isArray(stats.daily_usage)) return stats.daily_usage;
    const derived: UsageStatsDailyEntry[] = [];
    for (const s of stats.sessions || []) {
      const ts = s.last_active || s.first_active;
      const date = ts > 0 ? localDayKey(ts * 1000) : "";
      if (!date) continue;
      derived.push({
        date,
        model: s.model || "",
        model_status: s.model_status,
        channel: s.channel || "normal",
        input_tokens: s.input_tokens || 0,
        output_tokens: s.output_tokens || 0,
        total_tokens: s.total_tokens || 0,
        turns: s.turns || 0,
      });
    }
    return derived;
}

function formatUsagePercent(rate: number): string {
    const clamped = Math.max(0, Math.min(1, Number(rate) || 0));
    const pct = clamped * 100;
    return `${pct > 0 && pct < 1 ? pct.toFixed(2) : pct.toFixed(1)}%`;
}

function promptCacheKindLabel(kind: string): string {
    const normalized = String(kind || "").trim();
    if (!normalized) return t("settings.promptCacheKindUnknown");
    const key = `settings.promptCacheKind${normalized.charAt(0).toUpperCase()}${normalized.slice(1)}`;
    const translated = t(key);
    return translated === key ? normalized : translated;
}

export function _renderPromptCacheCardImpl(
    this: any,
    report: PromptCacheReportEvent | null,
): string {
    const header = (meta: string): string => `
      <div class="prompt-cache-header">
        <span class="prompt-cache-title">
          ${lucideIcon("gauge", "lucide section-title-icon")}
          <span class="section-title-text">${this.esc(t("settings.promptCacheTitle"))}</span>
        </span>
        ${meta ? `<span class="prompt-cache-meta">${this.esc(meta)}</span>` : ""}
      </div>`;
    if (!report) {
      return `
      <div class="usage-chart-box prompt-cache-card">
        ${header("")}
        <div class="prompt-cache-empty-text">${this.esc(t("settings.promptCacheEmpty"))}</div>
      </div>`;
    }
    const metaParts: string[] = [];
    if (report.model) metaParts.push(report.model);
    if (report.turn > 0) metaParts.push(t("settings.promptCacheTurn", { turn: report.turn }));
    if (report.prefix_hash) metaParts.push(report.prefix_hash.slice(0, 12));
    const stable = report.changed_kind === "none";
    const sectionText = report.first_changed_section
      || report.first_changed_label
      || t("settings.promptCacheNoSection");
    const breakLine = stable
      ? t("settings.promptCacheNoDrift")
      : t("settings.promptCacheFirstBreak", { section: sectionText });
    const chips = [
      `<span class="prompt-cache-chip${stable ? "" : " is-warn"}">${this.esc(promptCacheKindLabel(report.changed_kind))}</span>`,
      report.tools_changed
        ? `<span class="prompt-cache-chip is-warn">${this.esc(t("settings.promptCacheToolsChanged"))}</span>`
        : "",
      report.cache_boundary_breached
        ? `<span class="prompt-cache-chip is-danger">${this.esc(t("settings.promptCacheBoundaryBreached"))}</span>`
        : "",
    ].filter(Boolean).join("");
    const stat = (value: string | number, labelKey: string): string => `
      <div class="prompt-cache-stat">
        <div class="prompt-cache-stat-value">${this.esc(String(value))}</div>
        <div class="prompt-cache-stat-label">${this.esc(t(labelKey))}</div>
      </div>`;
    const sourceLine = [report.cache_read_source, report.cache_write_source].filter(Boolean).join(" / ");
    const segmentsLine = report.segment_count > 0
      ? t("settings.promptCacheSegments", {
          stable: report.stable_segments,
          total: report.segment_count,
          kb: (report.total_bytes / 1024).toFixed(1),
        })
      : "";
    return `
      <div class="usage-chart-box prompt-cache-card">
        ${header(metaParts.join(" · "))}
        <div class="prompt-cache-grid">
          ${stat(formatUsagePercent(report.hit_rate), "settings.promptCacheHitRate")}
          ${stat(formatUsagePercent(report.cumulative_hit_rate), "settings.promptCacheCumulativeHitRate")}
          ${stat(this._formatNumber(report.prompt_tokens_total), "settings.promptCachePromptTokens")}
          ${stat(this._formatNumber(report.cache_read_tokens), "settings.promptCacheCacheRead")}
          ${stat(this._formatNumber(report.cache_creation_tokens), "settings.promptCacheCacheWrite")}
          ${stat(report.cumulative_requests, "settings.promptCacheRequests")}
        </div>
        <div class="prompt-cache-diagnosis">
          <div class="prompt-cache-row">${chips}</div>
          <div class="prompt-cache-break">${this.esc(breakLine)}</div>
          ${segmentsLine ? `<div class="prompt-cache-source">${this.esc(segmentsLine)}</div>` : ""}
          ${sourceLine ? `<div class="prompt-cache-source">${this.esc(t("settings.promptCacheSourceMapping", { fields: sourceLine }))}</div>` : ""}
        </div>
      </div>`;
}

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
      const promptCache = getState().promptCacheReport || null;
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
        promptCache === this._lastUsagePromptCacheRendered &&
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
            </div>
            <section class="usage-section" id="usage-prompt-cache-section"></section>`;
          document.getElementById("btn-refresh-usage-empty")?.addEventListener("click", () => {
            send({ type: "get_usage_stats" });
          });
        }
        const emptyCacheSection = el.querySelector("#usage-prompt-cache-section") as HTMLElement | null;
        if (emptyCacheSection) {
          emptyCacheSection.innerHTML = this._renderPromptCacheCard(promptCache);
          if (typeof (window as any).lucide !== "undefined") {
            (window as any).lucide.createIcons({ root: emptyCacheSection });
          }
        } else if (typeof (window as any).lucide !== "undefined") {
          (window as any).lucide.createIcons({ root: el });
        }
        this._lastUsageStatsRendered = stats;
        this._lastUsagePromptCacheRendered = promptCache;
        this._lastUsageMutedRendered = muted;
        this._lastUsageGroupByRendered = this._usageGroupBy;
        this._lastUsageLocaleRendered = locale;
        return;
      }

      const groupBy = this._usageGroupBy;
      const daily = usageDailyEntries(stats);
      const model = this._computeUsageChartModel(daily, groupBy);

      // Build the static shell (title + icon + metrics container + activity
      // heatmap + chart box) only when it isn't already present.  A refresh /
      // autorun / re-entry that finds an existing shell skips the DOM rewrite
      // and only updates the concrete data below — the chart instance is
      // reused and only the heatmap section re-renders when data changes.
      const needsShell = !el.querySelector("#usage-metrics");

      if (needsShell) {
        const heatmap = this._renderUsageHeatmap(daily, muted);
        const unifiedChart = this._renderUnifiedDailyBarChart(model, groupBy, muted);
        el.innerHTML = `
          <div class="usage-dashboard">
            <div class="settings-section-title usage-dashboard-title">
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
              ${this._metricHtml("usage-metric-tools", stats.total_tool_calls, "settings.totalToolCalls")}
              <div class="usage-metric-vr"></div>
              ${this._metricHtml("usage-metric-cache-hit", formatUsagePercent(stats.cache_hit_rate || 0), "summary.cacheHitRate")}
            </div>

            <section class="usage-section" id="usage-prompt-cache-section">
              ${this._renderPromptCacheCard(promptCache)}
            </section>

            <section class="usage-section" id="usage-heatmap-section">
              ${heatmap}
            </section>

            <section class="usage-section">
              ${unifiedChart}
            </section>
          </div>`;

        document.getElementById("btn-refresh-usage-chart")?.addEventListener("click", () => {
          send({ type: "get_usage_stats" });
        });
        el.querySelectorAll(".usage-groupby-seg .seg-item").forEach((btn: Element) => {
          btn.addEventListener("click", () => {
            const mode = (btn as HTMLElement).getAttribute("data-groupby") as "model" | "channel";
            if (mode) this._applyUsageGrouping(mode);
          });
        });
        // Legend pager: the dots below the six-card page switch pages on
        // click, and a wheel glide over the legend flips them just like the
        // sidebar home board's pager.
        const legendEl = el.querySelector(".usage-legend") as HTMLElement | null;
        if (legendEl) {
          const redrawLegend = (page: number): void => {
            this._usageLegendPage = page;
            const st = getState().usageStats;
            if (!st) return;
            const next = this._computeUsageChartModel(usageDailyEntries(st), this._usageGroupBy);
            legendEl.innerHTML = next.legendHtml;
            this._usageLegendWheelAccum = 0;
          };
          legendEl.addEventListener("click", (e) => {
            const dot = (e.target as HTMLElement).closest?.(".usage-legend-dot") as HTMLElement | null;
            if (!dot) return;
            const page = parseInt(dot.dataset.page || "0", 10) || 0;
            redrawLegend(page);
          });
          legendEl.addEventListener("wheel", (e: WheelEvent) => {
            const dots = legendEl.querySelectorAll(".usage-legend-dot").length;
            if (dots <= 1) return;
            e.preventDefault();
            this._usageLegendWheelAccum += e.deltaY || e.deltaX;
            if (Math.abs(this._usageLegendWheelAccum) < 50) return;
            const dir = this._usageLegendWheelAccum > 0 ? 1 : -1;
            this._usageLegendWheelAccum = 0;
            const next = Math.max(0, Math.min(dots - 1, (Number(this._usageLegendPage) || 0) + dir));
            if (next !== this._usageLegendPage) redrawLegend(next);
          }, { passive: false });
        }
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
      this._setMetricValue(el, "usage-metric-tools", String(stats.total_tool_calls));
      this._setMetricValue(el, "usage-metric-cache-hit", formatUsagePercent(stats.cache_hit_rate || 0));

      const promptCacheSection = el.querySelector("#usage-prompt-cache-section") as HTMLElement | null;
      if (!needsShell && promptCacheSection) {
        promptCacheSection.innerHTML = this._renderPromptCacheCard(promptCache);
        if (typeof (window as any).lucide !== "undefined") {
          (window as any).lucide.createIcons({ root: promptCacheSection });
        }
      }

      // Refresh the heatmap on subsequent data pushes so it never goes stale
      // behind the updated KPI grid and daily chart.
      if (!needsShell) {
        const heatSection = el.querySelector("#usage-heatmap-section") as HTMLElement | null;
        if (heatSection) {
          heatSection.innerHTML = this._renderUsageHeatmap(usageDailyEntries(stats), muted);
          if (typeof (window as any).lucide !== "undefined") {
            (window as any).lucide.createIcons({ root: heatSection });
          }
        }
      }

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
          const usageStyle = getComputedStyle(el);
          const gridColor = usageStyle.getPropertyValue("--border-light").trim() || "rgba(128,128,128,0.12)";
          this._usageBarChart = new Chart(canvas, {
            type: "bar",
            data: { labels: data.labels, datasets: data.datasets },
            plugins: [USAGE_STACKED_BARS_PLUGIN],
            options: {
              responsive: true,
              maintainAspectRatio: false,
              interaction: { mode: "index", intersect: false },
              layout: { padding: { top: 4 } },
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
                  grid: { display: false },
                  border: { display: false },
                  ticks: {
                    color: muted,
                    font: { size: 10 },
                    maxRotation: 0,
                    autoSkip: true,
                    maxTicksLimit: 8,
                    padding: 6,
                  },
                },
                y: {
                  stacked: true,
                  beginAtZero: true,
                  grid: { color: gridColor, drawTicks: false },
                  border: { display: false },
                  ticks: {
                    color: muted,
                    font: { size: 10 },
                    padding: 8,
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
      this._lastUsagePromptCacheRendered = promptCache;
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
    daily: UsageStatsDailyEntry[],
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
    const entries = daily.filter((e) => (e.total_tokens || 0) > 0 && e.date);
    // Collect every day that has real token usage, sorted ascending.
    const daySet = new Set<string>();
    for (const e of entries) daySet.add(e.date);
    const allDays = Array.from(daySet).sort();
    // Cap the bar chart to the most recent 60 days so bars stay readable
    // with many models.  Older days still feed the heatmap; the header total
    // stays cumulative.
    const BAR_CHART_DAY_LIMIT = 60;
    const days = allDays.slice(-BAR_CHART_DAY_LIMIT);

    // Collect every group (model or channel) that appears, sort by total tokens descending.
    // Demo mode masks model group names (legend, chart tooltips, dataset labels
    // all render from the masked key); channel names are built-in mode labels.
    const groupKeyOf = (e: UsageStatsDailyEntry): string => {
      if (groupBy === "model") {
        const raw = (e.model || "").trim();
        const name = (!raw || raw === "unknown" || raw === "(unknown model)")
          ? (t("settings.unknownModel") || "Unknown model")
          : raw;
        return isDemoMode() ? demoModelName(name) : name;
      }
      return this._channelDisplayName(e.channel || "normal");
    };
    const groupTotals: Record<string, { tokens: number; status?: string }> = {};
    for (const e of entries) {
      const g = groupKeyOf(e);
      if (!groupTotals[g]) {
        groupTotals[g] = { tokens: 0, status: e.model_status };
      } else if (groupBy === "model" && e.model_status === "deleted") {
        groupTotals[g].status = "deleted";
      }
      groupTotals[g].tokens += e.total_tokens || 0;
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
    for (const e of entries) {
      const dk = e.date;
      const g = groupKeyOf(e);
      if (!cellMap[dk]) cellMap[dk] = {};
      if (!cellMap[dk][g]) cellMap[dk][g] = { tokens: 0, count: 0, turns: 0, tools: 0 };
      const cell = cellMap[dk][g];
      cell.tokens += e.total_tokens || 0;
      cell.count += 1;
      cell.turns += e.turns || 0;
    }

    const truncated = allDays.length > days.length;
    const labels = days.map((d) => this._shortDay(d));
    const datasets = groupOrder.map((g) => ({
      label: g,
      data: days.map((d) => cellMap[d]?.[g]?.tokens || 0),
      // Native bars stay transparent; USAGE_STACKED_BARS_PLUGIN paints each
      // day's full stack as one seamless, single-rectangle bar with these
      // colours.  Geometry stays on the dataset for hover/tooltip hit testing.
      backgroundColor: "transparent",
      borderColor: "transparent",
      borderWidth: 0,
      usageColor: groupColor[g],
      borderRadius: 0,
      maxBarThickness: 26,
      stack: "usage",
    }));
    this._usageBarChartData = { labels, datasets };

    // Legend cards: six per page (the same pager dots used by the sidebar
    // home board sit below the grid for the rest), sorted by token total,
    // showing the exact colour swatch used by the stacked bars and its token
    // total.  Removed models keep their real id and are marked by a slash
    // across the colour dot; the hover tooltip carries only the name and
    // token total.
    const USAGE_LEGEND_PAGE_SIZE = 6;
    const legendEntries = groupOrder.filter((g) => (groupTotals[g]?.tokens || 0) > 0);
    const legendPageCount = Math.max(1, Math.ceil(legendEntries.length / USAGE_LEGEND_PAGE_SIZE));
    const legendPage = Math.max(0, Math.min(legendPageCount - 1, Number(this._usageLegendPage) || 0));
    this._usageLegendPage = legendPage;
    const visibleEntries = legendEntries.slice(
      legendPage * USAGE_LEGEND_PAGE_SIZE,
      (legendPage + 1) * USAGE_LEGEND_PAGE_SIZE,
    );
    const legendItemsHtml = visibleEntries
      .map((g) => {
        const color = groupColor[g];
        const total = groupTotals[g]?.tokens || 0;
        const isDeleted = groupBy === "model" && groupTotals[g]?.status === "deleted";
        const tipLines = [g, `${t("settings.usageTipTokens")}: ${this._formatNumber(total)}`];
        return `
          <div class="usage-legend-item" data-tooltip="${this.esc(tipLines.join("\n"))}">
            <span class="usage-model-dot${isDeleted ? " usage-model-dot--deleted" : ""}" style="background:${color}"></span>
            <span class="usage-legend-name">${this.esc(g)}</span>
            <span class="usage-legend-value">${this._formatNumber(total)}</span>
          </div>`;
      })
      .join("");
    const legendDotsHtml = legendPageCount > 1
      ? `<div class="usage-legend-dots si-grid-dots">${Array.from({ length: legendPageCount }, (_, i) =>
          `<button class="si-grid-dot usage-legend-dot${i === legendPage ? " active" : ""}" data-page="${i}" aria-label="${i + 1}"></button>`).join("")}</div>`
      : "";
    const legendHtml = legendItemsHtml + legendDotsHtml;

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
    this._usageLegendPage = 0;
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
      const chartBox = el.querySelector("#usage-daily-chart-box") as HTMLElement | null;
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
        const model = this._computeUsageChartModel(usageDailyEntries(stats), liveMode);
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
      <div class="usage-chart-box" id="usage-daily-chart-box">
        ${model.truncated ? `<div class="usage-chart-note">${t("settings.olderDaysHidden")}</div>` : ""}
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
/**
 * Render a calendar activity heatmap (weeks × weekdays).  Each cell is one
 * calendar day, coloured by total tokens consumed that day across all models;
 * the grid spans the most recent 30 weeks ending on the latest active week.
 * Empty cells stay neutral, activity ramps up in the theme accent, and today
 * is ringed with the accent colour.
 */
export function _renderUsageHeatmapImpl(this: any, daily: UsageStatsDailyEntry[], _muted: string): string {
    if (!daily || daily.length === 0) return "";
    const loc = getIntlLocale();

    const dayTokens: Record<string, number> = {};
    let latestKey = "";
    for (const d of daily) {
      const key = (d.date || "").trim();
      const tokens = d.total_tokens || 0;
      if (!/^\d{4}-\d{2}-\d{2}$/.test(key) || tokens <= 0) continue;
      dayTokens[key] = (dayTokens[key] || 0) + tokens;
      if (key > latestKey) latestKey = key;
    }
    if (!latestKey) return "";

    const dateParts = latestKey.split("-").map(Number);
    const latestDay = new Date(Date.UTC(dateParts[0], dateParts[1] - 1, dateParts[2]));
    const isoKey = (d: Date): string =>
      `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, "0")}-${String(d.getUTCDate()).padStart(2, "0")}`;
    // Monday = row 0 … Sunday = row 6.
    const rowOf = (d: Date): number => (d.getUTCDay() + 6) % 7;

    const now = Date.now();
    const endDate = new Date(latestDay);
    endDate.setUTCDate(endDate.getUTCDate() + (6 - rowOf(endDate)));
    const WEEKS = 30;
    const numDays = WEEKS * 7;
    const startDate = new Date(endDate);
    startDate.setUTCDate(startDate.getUTCDate() - (numDays - 1));
    const startKey = isoKey(startDate);
    const endKey = isoKey(endDate);

    let maxCell = 0;
    for (const key of Object.keys(dayTokens)) {
      if (key >= startKey && key <= endKey && dayTokens[key] > maxCell) {
        maxCell = dayTokens[key];
      }
    }
    if (maxCell <= 0) maxCell = 1;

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
      const ratio = v / maxCell;
      if (ratio > 0.75) return ramp[4];
      if (ratio > 0.5) return ramp[3];
      if (ratio > 0.25) return ramp[2];
      return ramp[1];
    };

    const cellSize = 14;
    const cellGap = 4;
    const stride = cellSize + cellGap;
    const cellRadius = 4;
    const PL = 34;
    const PR = 6;
    const PT = 22;
    const PB = 6;
    const W = PL + WEEKS * stride - cellGap + PR;
    const H = PT + 7 * stride - cellGap + PB;

    // Month labels along the top; one per month column, never two adjacent.
    const monthLabels: string[] = [];
    let lastMonth = -1;
    let lastLabelCol = -99;
    for (let w = 0; w < WEEKS; w++) {
      const colDate = new Date(startDate);
      colDate.setUTCDate(colDate.getUTCDate() + w * 7);
      const m = colDate.getUTCMonth();
      if (m !== lastMonth) {
        if (w === 0 || w - lastLabelCol >= 3) {
          const nearEnd = w >= WEEKS - 2;
          const tx = PL + w * stride + (nearEnd ? cellSize : 0);
          monthLabels.push(
            `<text x="${tx.toFixed(1)}" y="13" text-anchor="${nearEnd ? "end" : "start"}" ` +
            `dominant-baseline="central" fill="var(--text-secondary)" ` +
            `style="font-size:10px;font-weight:500;font-family:var(--font-sans);">` +
            `${colDate.toLocaleDateString(loc, { month: "short", timeZone: "UTC" })}</text>`
          );
          lastLabelCol = w;
        }
        lastMonth = m;
      }
    }

    // Weekday labels down the left edge (Mon / Wed / Fri).
    const weekdayFmt = new Intl.DateTimeFormat(loc, { weekday: "short", timeZone: "UTC" });
    const weekdayLabels: string[] = [];
    for (const row of [0, 2, 4]) {
      const ref = new Date(Date.UTC(2024, 0, 1 + row)); // 2024-01-01 is a Monday
      const y = PT + row * stride + cellSize / 2;
      weekdayLabels.push(
        `<text x="${(PL - 8).toFixed(1)}" y="${y.toFixed(1)}" text-anchor="end" ` +
        `dominant-baseline="central" fill="var(--text-muted)" ` +
        `style="font-size:10px;font-weight:500;font-family:var(--font-sans);">` +
        `${weekdayFmt.format(ref)}</text>`
      );
    }

    const todayKey = this._formatDayKey(Math.floor(now / 1000));
    let todayUtcMs = now;
    if (/^\d{4}-\d{2}-\d{2}$/.test(todayKey)) {
      const tp = todayKey.split("-").map(Number);
      todayUtcMs = Date.UTC(tp[0], tp[1] - 1, tp[2]);
    }
    const cells: string[] = [];
    for (let w = 0; w < WEEKS; w++) {
      for (let row = 0; row < 7; row++) {
        const d = new Date(startDate);
        d.setUTCDate(startDate.getUTCDate() + w * 7 + row);
        const dayKey = isoKey(d);
        const v = dayTokens[dayKey] || 0;
        const isToday = dayKey === todayKey;
        const isFuture = d.getTime() > todayUtcMs;
        const x = PL + w * stride;
        const y = PT + row * stride;
        const fill = isFuture ? ramp[0] : pickColor(v);
        const dayLabel = formatDayKey(dayKey);
        const tooltip = v > 0
          ? `${dayLabel}\n${t("settings.usageTipTokens")}: ${this._formatNumber(v)}`
          : `${dayLabel}\n${t("settings.usageNoActivity")}`;
        const stroke = isToday
          ? "var(--accent)"
          : "var(--usage-hm-border, rgba(15, 23, 42, 0.08))";
        const strokeW = isToday ? 1.25 : 0.75;
        cells.push(
          `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${cellSize}" height="${cellSize}" ` +
          `rx="${cellRadius}" ry="${cellRadius}" fill="${fill}" ` +
          `stroke="${stroke}" stroke-width="${strokeW}"` +
          `${isFuture ? ' opacity="0.45"' : ""} class="usage-hm-cell" ` +
          `data-day="${this.esc(dayKey)}" ` +
          `data-tooltip="${this.esc(tooltip)}"></rect>`
        );
      }
    }

    const activeDays = Object.keys(dayTokens).filter(k => k >= startKey && k <= endKey).length;
    const statsHtml = `
      <div class="usage-heatmap-stats">
        <span class="usage-heatmap-stat"><span class="usage-heatmap-num">${activeDays}</span> ${t("settings.activeDays") || "active days"}</span>
        <span class="usage-heatmap-stat-divider"></span>
        <span class="usage-heatmap-stat"><span class="usage-heatmap-num">${numDays}</span> ${t("settings.days") || "days"}</span>
      </div>`;
    const rampHtml = ramp
      .map(c => `<span class="usage-hm-swatch" style="background:${c}"></span>`)
      .join("");
    const legendHtml = `
      <div class="usage-heatmap-legend">
        <span class="usage-heatmap-legend-label">${t("settings.less") || "Less"}</span>
        <span class="usage-heatmap-ramp">${rampHtml}</span>
        <span class="usage-heatmap-legend-label">${t("settings.more") || "More"}</span>
      </div>`;

    return `
      <div class="settings-section-title">
        ${lucideIcon("calendar-days", "lucide section-title-icon")}
        <span class="section-title-text">${t("settings.activityHeatmap") || "Activity heatmap"}</span>
      </div>
      <div class="usage-chart-box usage-heatmap-card">
        <div class="usage-heatmap-scroll">
          <svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img"
            aria-label="${this.esc(t("settings.activityHeatmap") || "Activity heatmap")}"
            xmlns="http://www.w3.org/2000/svg" style="width:${W}px;height:${H}px;display:block;margin-inline:auto">
            ${monthLabels.join("")}
            ${weekdayLabels.join("")}
            ${cells.join("")}
          </svg>
        </div>
        <div class="usage-heatmap-footer">
          ${statsHtml}
          ${legendHtml}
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

