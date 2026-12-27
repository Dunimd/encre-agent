# `desktop/renderer/src/plugin_sdk/contract.ts`

| Field | Value |
|---|---|
| Size | 330 lines |
| Source | [contract.ts](../../../../desktop/renderer/src/plugin_sdk/contract.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `PLUGIN_SDK_VERSION` | const | `export const PLUGIN_SDK_VERSION = "1.0.0";` | PUBLIC |
| `PLUGIN_UI_CONTRACT_VERSION` | const | `export const PLUGIN_UI_CONTRACT_VERSION = 1;` | PUBLIC |
| `EA_UI_CLASS_MAP` | const | `export const EA_UI_CLASS_MAP = {` | PUBLIC |
| `EaUiClassAlias` | type | `export type EaUiClassAlias = keyof typeof EA_UI_CLASS_MAP;` | PUBLIC |
| `EA_UI_MODULE_NAMES` | const | `export const EA_UI_MODULE_NAMES = [` | PUBLIC |
| `EaUiModuleName` | type | `export type EaUiModuleName = (typeof EA_UI_MODULE_NAMES)[number];` | PUBLIC |
| `EA_UI_RPC_NAMES` | const | `export const EA_UI_RPC_NAMES = [` | PUBLIC |
| `EaUiRpcName` | type | `export type EaUiRpcName = (typeof EA_UI_RPC_NAMES)[number];` | PUBLIC |
| `EA_UI_IFRAME_RPC_ALLOWLIST` | const | `export const EA_UI_IFRAME_RPC_ALLOWLIST = [` | PUBLIC |
| `PLUGIN_SLOTS` | const | `export const PLUGIN_SLOTS = {` | PUBLIC |
| `PluginSlotId` | type | `export type PluginSlotId = (typeof PLUGIN_SLOTS)[keyof typeof PLUGIN_SLOTS];` | PUBLIC |
| `PLUGIN_CONTRIBUTION_KINDS` | const | `export const PLUGIN_CONTRIBUTION_KINDS = [` | PUBLIC |
| `PluginContributionKind` | type | `export type PluginContributionKind = (typeof PLUGIN_CONTRIBUTION_KINDS)[number];` | PUBLIC |
| `PLUGIN_LOCATION_KINDS` | const | `export const PLUGIN_LOCATION_KINDS = [` | PUBLIC |
| `PluginLocationKind` | type | `export type PluginLocationKind = (typeof PLUGIN_LOCATION_KINDS)[number];` | PUBLIC |
| `PLUGIN_LOCATION_POSITIONS` | const | `export const PLUGIN_LOCATION_POSITIONS = [` | PUBLIC |
| `PluginLocationPosition` | type | `export type PluginLocationPosition = (typeof PLUGIN_LOCATION_POSITIONS)[number];` | PUBLIC |
| `EA_UI_WIDGETS` | const | `export const EA_UI_WIDGETS: Record<string, { tpl: string; label: string }> = {` | PUBLIC |
| `EaUiIframeRpcName` | type | `export type EaUiIframeRpcName = (typeof EA_UI_IFRAME_RPC_ALLOWLIST)[number];` | PUBLIC |
