# `desktop/renderer/src/features/plugin_contributions.ts`

| Field | Value |
|---|---|
| Size | 687 lines |
| Source | [plugin_contributions.ts](../../../../desktop/renderer/src/features/plugin_contributions.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `PluginSettingRow` | interface | `export interface PluginSettingRow {` | PUBLIC |
| `PluginSettingsSpec` | interface | `export interface PluginSettingsSpec {` | PUBLIC |
| `PluginContextMenuSpec` | interface | `export interface PluginContextMenuSpec {` | PUBLIC |
| `PluginSearchModeSpec` | interface | `export interface PluginSearchModeSpec {` | PUBLIC |
| `PluginThemeSpec` | interface | `export interface PluginThemeSpec {` | PUBLIC |
| `PluginOverrideSpec` | interface | `export interface PluginOverrideSpec {` | PUBLIC |
| `PluginJsModuleSpec` | interface | `export interface PluginJsModuleSpec {` | PUBLIC |
| `PluginContributionSpec` | type | `export type PluginContributionSpec =` | PUBLIC |
| `PluginContribution` | interface | `export interface PluginContribution {` | PUBLIC |
| `SettingsHelpers` | interface | `export interface SettingsHelpers {` | PUBLIC |
| `renderRowsHtml` | function | `export function renderRowsHtml(plugin: string, rows: PluginSettingRow[], helpers: SettingsHelpers): string {` | PUBLIC |
| `mountPluginSettingPages` | function | `export function mountPluginSettingPages(helpers: SettingsHelpers): void {` | PUBLIC |
| `generalSectionsHtml` | function | `export function generalSectionsHtml(helpers: SettingsHelpers): string {` | PUBLIC |
| `bindGeneralSections` | function | `export function bindGeneralSections(container: HTMLElement, helpers: SettingsHelpers): void {` | PUBLIC |
| `pluginContextMenuItems` | function | `export function pluginContextMenuItems(surface: string): { plugin: string; label: string; icon?: string; danger?: boolean; action?…` | PUBLIC |
| `pluginMenuSpecs` | function | `export function pluginMenuSpecs(surface: string, payload: Record<string, unknown> = {}): ContextMenuItemSpec[] {` | PUBLIC |
| `pluginSearchModes` | function | `export function pluginSearchModes(): { plugin: string; id: string; label: string; description?: string; icon?: string }[] {` | PUBLIC |
| `sendPluginUiAction` | function | `export function sendPluginUiAction(kind: string, plugin: string, action: string, payload?: Record<string, unknown>): void {` | PUBLIC |
| `PluginUiResultHandler` | type | `export type PluginUiResultHandler = (result: PluginUiResult) => void;` | PUBLIC |
| `onPluginUiResult` | function | `export function onPluginUiResult(handler: PluginUiResultHandler): () => void {` | PUBLIC |
| `syncPluginContributions` | function | `export function syncPluginContributions(list: PluginContribution[]): void {` | PUBLIC |
| `resetPluginContributions` | function | `export function resetPluginContributions(): void {` | PUBLIC |
| `pluginContributionCount` | function | `export function pluginContributionCount(): number {` | PUBLIC |
| `PluginPageEntry` | interface | `export interface PluginPageEntry {` | PUBLIC |
| `pluginSettingPages` | function | `export function pluginSettingPages(): PluginPageEntry[] {` | PUBLIC |

## INTERNAL — non-exported functions

`settingKey`, `settingsValue`, `applyThemeStyles`, `renderRow`, `bindRows`, `ensurePluginPage`, `prunePluginPages`, `bindPluginResultToasts`, `applySlotOverrides`

## Settings-row storage

`settingKey(plugin, row)` returns the canonical key
`plugin_config/<plugin>/<row.key || row.id>`. `settingsValue()` reads that key from
`state.settings` and falls back to `row.default`; `renderRow()` writes the same key into
the row's `data-plugin-setting`, dropdown, or color-picker binding. Changes go through the
normal `SettingsHelpers.saveSetting` / `configure` path and are persisted by
`config_store.set_plugin_config`, matching the runtime namespace used by
`PluginContext.plugin_config_get()` and `plugin_config_set()`. The former
`plugin.<plugin>.<key>` spelling was not an `EncreConfig` field and must not be used.
