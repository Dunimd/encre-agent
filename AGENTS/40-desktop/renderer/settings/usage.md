# `desktop/renderer/src/settings/usage.ts`

| Field | Value |
|---|---|
| Size | 1243 lines |
| Source | [usage.ts](../../../../desktop/renderer/src/settings/usage.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `_renderUsageSectionImpl` | function | `export async function _renderUsageSectionImpl(this: any): Promise<void> {` | PUBLIC |
| `_renderPromptCacheCardImpl` | function | `export function _renderPromptCacheCardImpl(this: any, report: PromptCacheReportEvent): string {` | PUBLIC |
| `_metricHtmlImpl` | function | `export function _metricHtmlImpl(this: any, id: string, value: string \| number, labelKey: string): string {` | PUBLIC |
| `_setMetricValueImpl` | function | `export function _setMetricValueImpl(this: any, root: HTMLElement, id: string, value: string): void {` | PUBLIC |
| `_computeUsageChartModelImpl` | function | `export function _computeUsageChartModelImpl(this: any, daily: UsageStatsDailyEntry[], groupBy: "model" \| "channel",): {` | PUBLIC |
| `_applyUsageGroupingImpl` | function | `export function _applyUsageGroupingImpl(this: any, mode: "model" \| "channel"): void {` | PUBLIC |
| `_channelDisplayNameImpl` | function | `export function _channelDisplayNameImpl(this: any, channel: string): string {` | PUBLIC |
| `_formatDayKeyImpl` | function | `export function _formatDayKeyImpl(this: any, timestamp: number): string {` | PUBLIC |
| `_renderUnifiedDailyBarChartImpl` | function | `export function _renderUnifiedDailyBarChartImpl(` | PUBLIC |
| `_shortDayImpl` | function | `export function _shortDayImpl(this: any, iso: string): string {` | PUBLIC |
| `_renderUsageHeatmapImpl` | function | `export function _renderUsageHeatmapImpl(this: any, daily: UsageStatsDailyEntry[], _muted: string): string {` | PUBLIC |
| `_renderSvgLineChartImpl` | function | `export function _renderSvgLineChartImpl(this: any, sessions: UsageStatsSessionEntry[], accent: string, muted: string): string {` | PUBLIC |
| `_renderSvgDonutChartImpl` | function | `export function _renderSvgDonutChartImpl(this: any, entries: [string, { total_tokens: number }][], accent: string): string {` | PUBLIC |
| `_renderSvgToolBarImpl` | function | `export function _renderSvgToolBarImpl(this: any, entries: [string, number][], secondary: string): string {` | PUBLIC |
| `_formatSessionDateImpl` | function | `export function _formatSessionDateImpl(this: any, timestamp: number): string {` | PUBLIC |
| `_formatNumberImpl` | function | `export function _formatNumberImpl(this: any, n: number): string {` | PUBLIC |

The daily-usage legend shows at most 6 cards per page; when there are more groups (both By model and By mode), the remaining entries are reached through the shared sidebar pager dots (`.si-grid-dots` / `.si-grid-dot`, `usage-legend-dot`) below the grid, switching on click or wheel. Page state lives on `_usageLegendPage` and resets to 0 when the grouping changes.

The usage panel also renders the `#usage-prompt-cache-section` diagnostic card (`_renderPromptCacheCardImpl`) from `state.promptCacheReport`: model/turn/prefix meta, per-turn and cumulative hit rates, prompt/cache-read/cache-write tokens, cumulative requests, first changed section/block, cache-boundary/changed-kind chips, stable segment KB counts and provider source fields; the KPI row includes a cache-hit metric (`usage-metric-cache-hit`).
