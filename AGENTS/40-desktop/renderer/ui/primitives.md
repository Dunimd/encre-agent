# `desktop/renderer/src/ui/primitives.ts`

| Field | Value |
|---|---|
| Size | 355 lines |
| Source | [primitives.ts](../../../../desktop/renderer/src/ui/primitives.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `CONNECTOR_ICON` | constant | `export const CONNECTOR_ICON = "connector";` | PUBLIC |
| `CUSTOM_ICON_SVGS` | constant | `export const CUSTOM_ICON_SVGS: Record<string, string> = {` | PUBLIC |
| `isCustomIcon` | function | `export function isCustomIcon(name: string): boolean {` | PUBLIC |
| `lucideIcon` | function | `export function lucideIcon(name: string, extra = "lucide", style = ""): string {` | PUBLIC |
| `spinnerHtml` | function | `export function spinnerHtml(extra = ""): string {` | PUBLIC |
| `SUBAGENT_GLYPH_SVG` | constant | `export const SUBAGENT_GLYPH_SVG = '<svg viewBox="0 0 24 24" …'` | PUBLIC |
| `subagentGlyph` | function | `export function subagentGlyph(): string {` | PUBLIC |
| `emptyTitle` | function | `export function emptyTitle(text: string): string {` | PUBLIC |
| `emptySub` | function | `export function emptySub(text: string): string {` | PUBLIC |
| `emptySubSpan` | function | `export function emptySubSpan(text: string): string {` | PUBLIC |
| `emptyCenter` | function | `export function emptyCenter(inner: string, attrs = ""): string {` | PUBLIC |
| `emptyState` | function | `export function emptyState(icon: string, title: string): string {` | PUBLIC |
| `emptyStateWithSub` | function | `export function emptyStateWithSub(icon: string, title: string, sub: string): string {` | PUBLIC |
| `emptyStateInner` | function | `export function emptyStateInner(icon: string, title: string, sub: string): string {` | PUBLIC |
| `modelEmpty` | function | `export function modelEmpty(text: string): string {` | PUBLIC |
| `chip` | function | `export function chip(className: string, text: string): string {` | PUBLIC |
| `sectionHeader` | function | `export function sectionHeader(className: string, text: string): string {` | PUBLIC |
| `settingsCard` | function | `export function settingsCard(extra = "", extraCls = ""): string {` | PUBLIC |
| `settingsItemDivider` | function | `export function settingsItemDivider(): string {` | PUBLIC |
| `settingsItemInfo` | function | `export function settingsItemInfo(title: string, desc = ""): string {` | PUBLIC |
| `settingsItemRow` | function | `export function settingsItemRow(info: string, control = "", attrs = "", extraCls = ""): string {` | PUBLIC |
| `modelFormRow` | function | `export function modelFormRow(inner: string, attrs = ""): string {` | PUBLIC |
| `modelFormLabel` | function | `export function modelFormLabel(forId = "", extra = "", variant = ""): string {` | PUBLIC |
| `modelFormHelpButton` | function | `export function modelFormHelpButton(tooltip: string): string {` | PUBLIC |
| `settingsItemControl` | function | `export function settingsItemControl(attrs = "", extraCls = ""): string {` | PUBLIC |
| `modelTableCell` | function | `export function modelTableCell(kind: string): string {` | PUBLIC |
| `siPanel` | function | `export function siPanel(header: string, content: string, collapsed: boolean): string {` | PUBLIC |
| `DropHintVariant` | type | `export type DropHintVariant = "files" \| "plugin"` | PUBLIC |
| `dropHintArtHtml` | function | `export function dropHintArtHtml(variant: DropHintVariant = "files"): string {` | PUBLIC |
| `DropHintOptions` | interface | `export interface DropHintOptions` | PUBLIC |
| `dropHintHtml` | function | `export function dropHintHtml(opts: DropHintOptions): string {` | PUBLIC |
| `bindModelFormEyeToggles` | function | `export function bindModelFormEyeToggles(root: HTMLElement, onReveal?: (input: HTMLInputElement) => void): void {` | PUBLIC |
| `statusDot` | function | `export function statusDot(cls = "", attrs = ""): string {` | PUBLIC |
| `loadingCenter` | function | `export function loadingCenter(attrs = ""): string {` | PUBLIC |

## Notes

`CUSTOM_ICON_SVGS` holds in-house glyphs Lucide does not ship: `mode-plan`
(checklist with a leading check), `mode-goal` (crosshair ring with four
inward ticks) and `CONNECTOR_ICON` (`connector`, the single unified connector
mark — official MCP mark geometry scaled into the 24×24 box; every IM/MCP
connector surface, chip, search row, summary header and marketplace entry
resolves through this name, and the old standalone `mcpMarkHtml` helper is
gone). `lucideIcon()` returns final inline `<svg>` markup for those names
(`isCustomIcon(name)`), and the regular `<i data-lucide>` placeholder
otherwise — every surface (palette, mode chip, pending dock, transcript
badge, search results) goes through this one helper, and the caller's CSS
colour (`mention-icon-*`, `--chip-accent`, `--mode-accent`) still tints it.
The mode icon contract gate in `desktop/build.js` asserts the two mode names
exist here and match the renderer/Python builtin tables.
