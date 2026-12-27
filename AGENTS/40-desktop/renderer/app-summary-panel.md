# `desktop/renderer/src/app-summary-panel.ts`

| Field | Value |
|---|---|
| Size | 594 lines |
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

`renderSummaryReferencesImpl` always appends a `data-open-orchestration` row
(`sessionInner.fromSubAgents`, with the workflow/team call count when present) at
the bottom of References, even when the list is empty. Clicking it closes the
summary panel and calls `window.__openOrchestrationSidebar()` to open the
Workflow/Team sidebar tab index.
