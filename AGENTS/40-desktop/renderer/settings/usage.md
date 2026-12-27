# `desktop/renderer/src/settings/usage.ts`

| Field | Value |
|---|---|
| Size | 1051 lines |
| Source | [usage.ts](../../../../desktop/renderer/src/settings/usage.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `_renderUsageSectionImpl` | function | `export async function _renderUsageSectionImpl(this: any): Promise<void> {` | PUBLIC |
| `_metricHtmlImpl` | function | `export function _metricHtmlImpl(this: any, id: string, value: string \| number, labelKey: string): string {` | PUBLIC |
| `_setMetricValueImpl` | function | `export function _setMetricValueImpl(this: any, root: HTMLElement, id: string, value: string): void {` | PUBLIC |
| `_computeUsageChartModelImpl` | function | `export function _computeUsageChartModelImpl(` | PUBLIC |
| `_applyUsageGroupingImpl` | function | `export function _applyUsageGroupingImpl(this: any, mode: "model" \| "channel"): void {` | PUBLIC |
| `_channelDisplayNameImpl` | function | `export function _channelDisplayNameImpl(this: any, channel: string): string {` | PUBLIC |
| `_formatDayKeyImpl` | function | `export function _formatDayKeyImpl(this: any, timestamp: number): string {` | PUBLIC |
| `_renderUnifiedDailyBarChartImpl` | function | `export function _renderUnifiedDailyBarChartImpl(` | PUBLIC |
| `_shortDayImpl` | function | `export function _shortDayImpl(this: any, iso: string): string {` | PUBLIC |
| `_renderUsageHeatmapImpl` | function | `export function _renderUsageHeatmapImpl(this: any, sessions: UsageStatsSessionEntry[], muted: string): string {` | PUBLIC |
| `_renderSvgLineChartImpl` | function | `export function _renderSvgLineChartImpl(this: any, sessions: UsageStatsSessionEntry[], accent: string, muted: string): string {` | PUBLIC |
| `_renderSvgDonutChartImpl` | function | `export function _renderSvgDonutChartImpl(this: any, entries: [string, { total_tokens: number }][], accent: string): string {` | PUBLIC |
| `_renderSvgToolBarImpl` | function | `export function _renderSvgToolBarImpl(this: any, entries: [string, number][], secondary: string): string {` | PUBLIC |
| `_formatSessionDateImpl` | function | `export function _formatSessionDateImpl(this: any, timestamp: number): string {` | PUBLIC |
| `_formatNumberImpl` | function | `export function _formatNumberImpl(this: any, n: number): string {` | PUBLIC |
| `_formatCacheRateImpl` | function | `export function _formatCacheRateImpl(this: any, rate: number \| undefined): string {` | PUBLIC |
