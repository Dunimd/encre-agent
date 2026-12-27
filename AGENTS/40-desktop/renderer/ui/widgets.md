# `desktop/renderer/src/ui/widgets.ts`

| Field | Value |
|---|---|
| Size | 83 lines |
| Source | [widgets.ts](../../../../desktop/renderer/src/ui/widgets.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `WidgetProps` | type | `export type WidgetProps = Record<string, unknown>;` | PUBLIC |
| `renderWidget` | function | `export function renderWidget(name: string, props: WidgetProps = {}): string {` | PUBLIC |
| `widgetNames` | function | `export function widgetNames(): string[] {` | PUBLIC |
| `hasWidget` | function | `export function hasWidget(name: string): boolean {` | PUBLIC |
| `widgetText` | function | `export function widgetText(value: unknown): string {` | PUBLIC |
| `widgetAttrs` | function | `export function widgetAttrs(attrs: Record<string, unknown> = {}): string {` | PUBLIC |
| `widgetExtraCls` | function | `export function widgetExtraCls(extra: unknown): string {` | PUBLIC |
