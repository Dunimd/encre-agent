# `desktop/renderer/src/app-summary-panel.ts`

| Field | Value |
|---|---|
| Size | 657 lines |
| Source | [app-summary-panel.ts](../../../desktop/renderer/src/app-summary-panel.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `bindSummaryPanelImpl` | function | `export function bindSummaryPanelImpl(this: any): void {` | PUBLIC |
| `isSummaryPanelOpenImpl` | function | `export function isSummaryPanelOpenImpl(this: any): boolean {` | PUBLIC |
| `showSummaryPanelImpl` | function | `export function showSummaryPanelImpl(this: any): void {` | PUBLIC |
| `openSummaryPanelImpl` | function | `export function openSummaryPanelImpl(this: any): void {` | PUBLIC |
| `closeSummaryPanelImpl` | function | `export function closeSummaryPanelImpl(this: any): void {` | PUBLIC |
| `renderSummaryPanelImpl` | function | `export function renderSummaryPanelImpl(this: any): void {` | PUBLIC |
| `spFmtTokensImpl` | function | `export function spFmtTokensImpl(this: any, n: number): string {` | PUBLIC |
| `spCtxSegmentsImpl` | function | `export function spCtxSegmentsImpl(this: any, st: ReturnType<typeof getState>): Array<{ tokens: number; cls: string }> {` | PUBLIC |
| `spCtxBarHtmlImpl` | function | `export function spCtxBarHtmlImpl(this: any, st: ReturnType<typeof getState>): string {` | PUBLIC |
| `renderContextRingImpl` | function | `export function renderContextRingImpl(this: any, st: ReturnType<typeof getState>): void {` | PUBLIC |
| `renderSummaryContextImpl` | function | `export function renderSummaryContextImpl(this: any, st: ReturnType<typeof getState>): void {` | PUBLIC |
| `renderSummaryContextDetailImpl` | function | `export function renderSummaryContextDetailImpl(this: any, st: ReturnType<typeof getState>, used: number, win: number): string {` | PUBLIC |
| `renderSummaryProgressImpl` | function | `export function renderSummaryProgressImpl(this: any, st: ReturnType<typeof getState>): void {` | PUBLIC |
| `renderSummaryArtifactsImpl` | function | `export function renderSummaryArtifactsImpl(this: any, st: ReturnType<typeof getState>): void {` | PUBLIC |
| `renderSummaryReferencesImpl` | function | `export function renderSummaryReferencesImpl(this: any, st: ReturnType<typeof getState>): void {` | PUBLIC |

The `#summary-subagents` section below References is a single entry row (`#summary-subagents-entry`) with the `sessionInner.fromSubAgents` title and the shared sidebar-entry `chevron-right` icon; it lists no runs inline. Clicking it closes the summary and opens the Sub-agents sidebar tab via `sessionInner.openOrchestrationTab()`.

`renderSummaryContextDetailImpl` renders the latest turn's cache hit rate centered at the bottom of the context detail page as a labelled value (`summary.cacheHitRate` + percentage). Above it is a compact hero (large overall percentage plus used / window token figures), the composition bar, and one clean row per segment showing colour chip, label, concrete token count and percentage; the panel's own section header stays the single title. The cache hit rate uses the same row recipe as those lines (neutral chip, label, right-aligned value). `renderContextRingImpl` feeds the thin 1.5px session-bar context ring (`--ring-pct`, 14px matching Lucide icons); the ring button shares `.btn-icon` hover/active chrome with its neighbours.
