# `desktop/renderer/src/ui/plugin_permissions.ts`

| Field | Value |
|---|---|
| Size | 312 lines |
| Source | [plugin_permissions.ts](../../../../desktop/renderer/src/ui/plugin_permissions.ts) |

## Purpose

Single source of truth for plugin permission vocabulary and presentation,
shared by the plugin manager (`features/market.ts`) and connector authorization
previews (`ui/connector_auth.ts`): surface tokens, resource grants and UI
grants resolve to the same icons, locale keys (`market.perm*`, `market.grant*`)
and risk tiers everywhere. `pluginPermissionSections()` / `pluginPermissionItems()`
flatten a manifest in the exact order the plugin manager renders (surface,
resource, UI); `connectorPluginPermissions(kind, name)` looks up the
owning connector plugin package via `pluginStates()` and returns all of its
manifest permissions except the default `connectors:register` token.

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `PermissionRisk` | type | `export type PermissionRisk = "low" \| "mid" \| "high";` | PUBLIC |
| `PermMeta` | interface | `export interface PermMeta {` | PUBLIC |
| `PluginPermissionItem` | interface | `export interface PluginPermissionItem {` | PUBLIC |
| `PluginPermissionSource` | interface | `export interface PluginPermissionSource {` | PUBLIC |
| `PluginPermissionSections` | interface | `export interface PluginPermissionSections {` | PUBLIC |
| `PERM_META` | const | `export const PERM_META: Record<string, PermMeta> = {` | PUBLIC |
| `permIconHtml` | function | `export function permIconHtml(icon: string): string {` | PUBLIC |
| `RESOURCE_PERMISSIONS` | const | `export const RESOURCE_PERMISSIONS = new Set([` | PUBLIC |
| `canonicalResourceKey` | function | `export function canonicalResourceKey(key: string): string {` | PUBLIC |
| `isResourceToken` | function | `export function isResourceToken(token: string): boolean {` | PUBLIC |
| `permMeta` | function | `export function permMeta(id: string): PermMeta {` | PUBLIC |
| `GRANT_LABELS` | const | `export const GRANT_LABELS: Record<string, string> = {` | PUBLIC |
| `grantMeta` | function | `export function grantMeta(key: string): { icon: string; risk: PermissionRisk } {` | PUBLIC |
| `pluginPermissionSections` | function | `export function pluginPermissionSections(source: PluginPermissionSource): PluginPermissionSections {` | PUBLIC |
| `pluginPermissionItems` | function | `export function pluginPermissionItems(source: PluginPermissionSource): PluginPermissionItem[] {` | PUBLIC |
| `connectorPluginState` | function | `export function connectorPluginState(kind: ConnectorKind, name: string): PluginStateEntry \| undefined {` | PUBLIC |
| `connectorPluginPermissions` | function | `export function connectorPluginPermissions(` | PUBLIC |